import json
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction, IntegrityError, DatabaseError
from django.db.models import Count
from django.db.models.deletion import ProtectedError, RestrictedError
from django.http import JsonResponse


from .common import _request_project_context
from pipecloud import models
from pipecloud.services import business_tables as service
from pipecloud.services import business_table_storage as storage


def api(methods):
    def decorate(function):
        @wraps(function)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                return JsonResponse({'error': '请求方法不支持'}, status=405)
            project, _, error = _request_project_context(request, required=True)
            if error:
                return JsonResponse({'error': error}, status=400)
            try:
                from pipecloud.services.rbac import require_permission, form_permission
                from django.core.exceptions import PermissionDenied
                try:
                    require_permission(request.user, project, form_permission(function.__name__,request.method))
                    if function.__name__ == 'apply_proposal': require_permission(request.user,project,'form.design')
                except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
                body = json.loads(request.body) if request.body else {}
                if not isinstance(body, dict):
                    raise service.TableError('请求内容无效')
                return JsonResponse(function(request, project, body, *args, **kwargs), json_dumps_params={'ensure_ascii': False})
            except ObjectDoesNotExist:
                return JsonResponse({'error': '表或记录不存在'}, status=404)
            except (service.TableError, ValueError, TypeError, DatabaseError, ProtectedError, RestrictedError) as exc:
                message = str(exc) if isinstance(exc, service.TableError) else '请求数据无效、键重复或记录仍被关联'
                return JsonResponse({'error': message}, status=400)
        return wrapped
    return decorate


@api({'GET', 'POST'})
def tables(request, project, body):
    if request.method == 'POST':
        return {'table': service.describe(service.save_definition(project, body))}
    from pipecloud.services.rbac import permissions_for
    codes=permissions_for(request.user,project)
    return {**service.catalog(project), 'canEdit':'form.design' in codes, 'permissions':sorted(codes)}


@api({'POST'})
def apply_proposal(request, project, body):
    from pipecloud.services.table_proposals import apply
    from django.core.signing import BadSignature
    try: table = apply(project, request.user, body.get('token', ''))
    except BadSignature: raise service.TableError('草稿已失效，请重新生成')
    return {'table': service.describe(table)}


@api({'GET', 'PATCH', 'DELETE'})
def table_detail(request, project, body, table_id):
    if request.method == 'PATCH':
        return {'table': service.describe(service.save_definition(project, body, table_id))}
    table = models.BusinessTable.objects.get(project=project, pk=table_id)
    if request.method == 'DELETE':
        with transaction.atomic():
            models.Project.objects.select_for_update().get(pk=project.pk)
            if body.get('revision') != table.revision:
                raise service.TableError('表结构已更新，请刷新后重试')
            for other in models.BusinessTable.objects.filter(project=project).exclude(pk=table.pk):
                if any((f.get('reference') or {}).get('table') == service.custom_key(table) for f in other.fields):
                    raise service.TableError(f'表仍被“{other.name}”关联，请先解除关联')
            table.delete()
        return {'deleted': True}
    return {'table': service.describe(table)}


@api({'GET', 'POST'})
def rows(request, project, body, table_id):
    table = models.BusinessTable.objects.get(project=project, pk=table_id)
    if request.method == 'POST':
        return {'row': service.record_payload(service.save_row(project, table_id, body))}
    page, size = max(1, int(request.GET.get('page', 1))), 50
    queryset = table.rows.order_by('id')
    total = queryset.count()
    page = min(page, max(1, (total + size - 1) // size))
    return {'table': service.describe(table), 'rows': [service.record_payload(row) for row in queryset[(page-1)*size:page*size]], 'total': total, 'page': page, 'totalPages': max(1, (total+size-1)//size)}


@api({'PATCH', 'DELETE'})
def row_detail(request, project, body, table_id, row_id):
    if request.method == 'PATCH':
        return {'row': service.record_payload(service.save_row(project, table_id, body, row_id))}
    with transaction.atomic():
        models.Project.objects.select_for_update().get(pk=project.pk)
        row = models.BusinessTableRow.objects.select_related('table').get(table_id=table_id, table__project=project, pk=row_id)
        if body.get('revision') != row.revision:
            raise service.TableError('记录已被修改，请刷新后重试')
        if row.incoming_links.exists():
            raise service.TableError('此记录正在被其他表关联，请先解除关联')
        storage.delete_row(row.table, row)
        row.delete()
    return {'deleted': True}


@api({'GET'})
def target_options(request, project, body):
    target = service.target_descriptor(project, request.GET.get('table', ''))
    field = request.GET.get('field', '')
    if not any(f['key'] == field and f['unique'] for f in target['fields']):
        raise service.TableError('请选择目标表的唯一键')
    search = request.GET.get('q', '')[:255]
    if 'table' in target:
        keys = models.BusinessTableKey.objects.filter(table=target['table'], field=field, value__icontains=search).order_by('value').values_list('value', flat=True)[:30]
    else:
        keys = target['query'].filter(**{f'{target["lookup"]}__icontains': search}).exclude(**{target['lookup']: ''}).order_by(target['lookup']).values_list(target['lookup'], flat=True).distinct()[:30]
    return {'options': [{'title': str(value), 'value': str(value)} for value in keys]}


@api({'GET'})
def linked_records(request, project, body, table_id, row_id):
    row = models.BusinessTableRow.objects.select_related('table').get(table_id=table_id, table__project=project, pk=row_id)
    linked = []
    for field in row.table.fields:
        reference = field.get('reference')
        value = row.values.get(field['key'])
        if not reference or value is None:
            continue
        try:
            target, record = service.resolve_reference(project, reference, value)
            if 'table' in target:
                values = {f['label']: record.values.get(f['key']) for f in target['fields']}
            else:
                values = {str(f.verbose_name): getattr(record, f.name) for f in target['model']._meta.fields if not f.is_relation and f.name not in {'id'}}
            linked.append({'field': field['label'], 'table': target['name'], 'key': value, 'values': values})
        except service.TableError as exc:
            linked.append({'field': field['label'], 'key': value, 'error': str(exc)})
    return {'links': linked}
