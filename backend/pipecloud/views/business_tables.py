import json

from django.core.exceptions import PermissionDenied

from pipecloud import models
from pipecloud.services import business_tables as service
from platform_core import data, data_access
from platform_core.form_access import resolve
from platform_core.form_api import form_api


@form_api({'GET', 'POST'})
def tables(request, project, body):
    if request.method == 'POST':
        return {'table': service.describe(service.save_definition(project, body))}
    from pipecloud.services.rbac import permissions_for
    codes=permissions_for(request.user,project)
    from platform_core.role_access import allows
    return {**service.catalog(project,statistics=request.GET.get('statistics')!='false',summary=request.GET.get('summary')=='true'), 'canEdit':allows(request.user, project, 'form.design', whole=True), 'permissions':sorted(codes)}


@form_api({'GET', 'PATCH', 'DELETE'})
def table_detail(request, project, body, table_id):
    if request.method == 'PATCH':
        saved = service.save_definition(project, body, table_id)
        return {'table': service.describe(saved), 'cleanupJobId': getattr(saved, 'cleanup_job_id', None)}
    table = resolve(project, table_id)
    if request.method == 'DELETE':
        service.delete_definition(project, table_id, body.get('revision'))
        return {'deleted': True}
    if request.GET.get('recycleBinSummary') == 'true':
        from platform_core.role_access import require, allows
        from platform_core.record_lifecycle import trash_summary
        require(request.user, project, 'form.design', table)
        if table.project_id != project.pk: raise PermissionDenied('共享表单由所属应用管理')
        return {**trash_summary(table), 'canEmpty': allows(request.user, project, 'form.record.delete', table)}
    return {'table': data.describe(data.DataContext(request.user,project,'http'),table)}


@form_api({'GET', 'POST'})
def rows(request, project, body, table_id):
    table = resolve(project, table_id)
    ctx=data.DataContext(request.user,project,'http')
    if request.method == 'POST':
        return {'row': data.write(ctx,table_id,body)}
    spec={'page':max(1,int(request.GET.get('page',1))),'page_size':int(request.GET.get('page_size',50))}
    for key in ('filter','sort','fields','expand'):
        if key in request.GET:spec[key]=json.loads(request.GET[key])
    return data.query(ctx,table_id,spec)


@form_api({'PATCH', 'DELETE'})
def row_detail(request, project, body, table_id, row_id):
    if request.method == 'PATCH':
        return {'row': data.write(data.DataContext(request.user,project,'http'),table_id,body,row_id)}
    from platform_core.record_lifecycle import delete
    return delete(project,request.user,table_id,row_id,body.get('revision'),schema_revision=body.get('schemaRevision') or 0)


@form_api({'GET'})
def target_options(request, project, body):
    target = service.target_descriptor(project, request.GET.get('table', ''))
    field = request.GET.get('field', '')
    if not any(f['key'] == field and f['unique'] for f in target['fields']):
        raise service.TableError('请选择目标表的唯一键')
    search = request.GET.get('q', '')[:255]
    if 'table' in target:
        table=target['table']
        if field not in data_access.queryable_fields(project,request.user,table): raise PermissionDenied('关联字段不可查询')
        visible=data_access.scoped_rows(project,request.user,table)
        if request.GET.get('candidate'):
            from platform_core.query_language import compile_filter
            condition=json.loads(request.GET['candidate'])
            if not isinstance(condition,dict) or set(condition)!={'field','value'}:
                raise service.TableError('候选条件无效')
            visible=compile_filter(visible,table,{**condition,'op':'eq'},request.user,
                                   data_access.queryable_fields(project,request.user,table))
        keys = models.BusinessTableKey.objects.filter(table=table,row__in=visible,field=field,value__icontains=search).order_by('value').values_list('value',flat=True)[:30]
    else:
        keys = target['query'].filter(**{f'{target["lookup"]}__icontains': search}).exclude(**{target['lookup']: ''}).order_by(target['lookup']).values_list(target['lookup'], flat=True).distinct()[:30]
    return {'options': [{'title': str(value), 'value': str(value)} for value in keys]}


@form_api({'GET'})
def linked_records(request, project, body, table_id, row_id):
    table=resolve(project, table_id)
    row = data_access.scoped_rows(project,request.user,table).get(pk=row_id)
    visible=data_access.row_fields(project,request.user,table,row)
    from platform_core.reference_expansion import legacy_links
    return {'links': legacy_links(data.DataContext(request.user,project,'http'),table,row,visible)}
