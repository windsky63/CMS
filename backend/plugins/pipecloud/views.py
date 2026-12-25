import json
from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.db import IntegrityError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from platform_core.context import Context
from pipecloud.services.business_tables import TableError
from . import services
from .calculations import calculate, OPERATIONS
from platform_core.form_access import accessible, describe_access
from plugins.pcf_idf.api import endpoint


@endpoint(['POST'])
def publish_model(request, ctx):
    from .model_publication import publish
    return publish(ctx, json.loads(request.body or '{}'))


@require_http_methods(['GET', 'POST'])
def workspace(request, role=None, action=None):
    try:
        context = Context.from_request(request, None, plugin_id='pipecloud')
        project, actor = context.project, context.user
        if role == 'constraints' and not action:
            if request.method == 'POST':
                services.save_sequence(context, json.loads(request.body))
            return JsonResponse(services.process_sequence(context))
        if request.method == 'GET':
            state = services.config(project, actor)
            if role:
                repo = services.Repository(project, actor, role)
                offset = max(0, int(request.GET.get('offset', 0)))
                limit = min(200, max(1, int(request.GET.get('limit', 100))))
                return JsonResponse({'rows': repo.rows(offset, limit), 'total': repo.table.rows.count(),
                                     'schemaRevision': repo.table.revision, 'table_id': repo.table.pk})
            return JsonResponse({'roles': list(services.templates().values()), 'configuration': state, 'operations': OPERATIONS,
                                 'forms': [dict(id=t.pk, name=t.name, fields=t.fields, revision=t.revision, **describe_access(t, project)) for t in accessible(project,actor).filter(project=project)]})
        body = json.loads(request.body)
        if not isinstance(body, dict):
            raise ValidationError('请求必须是对象')
        if role == 'calculate' and action is None:
            return JsonResponse(calculate(project, actor, body))
        if action == 'create':
            table = services.create_form(project, actor, role, body)
            return JsonResponse({'table_id': table.pk})
        if action == 'bind':
            table = services.bind(project, actor, role, body)
            return JsonResponse({'table_id': table.pk})
        if action == 'records':
            return JsonResponse({'rows': services.save_records(project, actor, role, body)})
        raise ValidationError('未知操作')
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist:
        return JsonResponse({'error': '表单或记录不存在，或未向当前应用共享'}, status=404)
    except (ValidationError, TableError, ValueError, TypeError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
    except IntegrityError:
        return JsonResponse({'error': '唯一键冲突或并发写入冲突，请刷新后重试'}, status=409)
