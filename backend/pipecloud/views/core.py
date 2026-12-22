import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.db.models.deletion import ProtectedError
from django.core.exceptions import PermissionDenied, ValidationError
from pipecloud.models import Project
from pipecloud.services.rbac import permissions_for, require_permission
from platform_core import applications


def payload(request):
    value = json.loads(request.body or '{}')
    if not isinstance(value, dict): raise ValueError('请求必须是对象')
    return value

def serialize(project, actor):
    return applications.describe_application(project, permissions_for(actor, project))


@require_http_methods(['POST'])
def order_spaces(request):
    try:
        body = payload(request)
        return JsonResponse({'rows': applications.reorder_applications(request.user, body.get('order'), body.get('previous_order'))})
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except (ValidationError, ValueError, TypeError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)},
                            status=409 if getattr(exc, 'code', '') == 'conflict' else 400)


@require_http_methods(['GET', 'POST'])
def spaces(request):
    if request.method == 'GET':
        try:
            applications.ensure_applications()
        except ValidationError as exc:
            return JsonResponse({'error': '插件初始化未完成：' + '；'.join(exc.messages)}, status=503)
        return JsonResponse({'rows': applications.application_catalog(request.user),
                             'application_types': applications.application_types()})
    try:
        body = payload(request)
        project = applications.create_application(request.user, body.get('name'), body.get('plugin_id'),
                                                  start_date=body.get('start_date'), icon=body.get('icon', 'document'), icon_background=body.get('icon_background', ''))
        request.created_application_id = project.pk
        return JsonResponse(serialize(project, request.user), status=201)
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except (ValidationError, ValueError, TypeError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)


@require_http_methods(['GET', 'PATCH', 'DELETE'])
def space(request, project_id):
    try:
        if request.method == 'PATCH':
            project = applications.update_application(request.user, project_id, payload(request))
            return JsonResponse(serialize(project, request.user))
        project = applications.visible_applications(Project.objects.all()).get(pk=project_id)
        if request.method == 'GET':
            require_permission(request.user, project, 'project.view')
            return JsonResponse(serialize(project, request.user))
        from platform_core.application_deletion import execute
        return JsonResponse(execute(request.user, project, payload(request)))
    except ProtectedError:
        return JsonResponse({'error': '应用包含插件绑定、流程定义或审批记录，不能直接删除；请保留业务数据'}, status=400)
    except Project.DoesNotExist:
        return JsonResponse({'error': '应用不存在'}, status=404)
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except (ValidationError, ValueError, TypeError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)


@require_http_methods(['GET'])
def deletion_preview(request, project_id):
    from platform_core.application_deletion import preview
    try:
        project = applications.visible_applications(Project.objects.all()).get(pk=project_id)
        return JsonResponse(preview(request.user, project))
    except Project.DoesNotExist: return JsonResponse({'error': '应用不存在'}, status=404)
    except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
    except ValidationError as exc: return JsonResponse({'error': '；'.join(exc.messages)}, status=400)
