import json
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.services.rbac import permissions_for
from pipecloud.models import Project
from .models import Notification
from . import inbox as service
from platform_core.role_access import permission_read


@permission_read()
def response(request, *, global_scope=False):
    if not request.user.is_authenticated or not request.user.is_active:return JsonResponse({'error':'请先登录'},status=401)
    project=None
    if not global_scope or request.GET.get('project_id'):
        try:project=Project.objects.get(pk=int(request.GET.get('project_id','')))
        except (ValueError,Project.DoesNotExist):return JsonResponse({'error':'应用不存在'},status=404)
        if 'project.view' not in permissions_for(request.user,project):return JsonResponse({'error':'没有应用权限'},status=403)
    try:
        if request.method=='PATCH':service.mark(request.user,json.loads(request.body),project=project)
        return JsonResponse(service.listing(request.user,project=project,status=request.GET.get('status','all'),kind=request.GET.get('category','all'),
                            page=int(request.GET.get('page',1)),size=int(request.GET.get('page_size',20 if global_scope else 100)),search=request.GET.get('search','')[:200]))
    except Notification.DoesNotExist:return JsonResponse({'error':'消息不存在或不可访问'},status=404)
    except (ValidationError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else '请求无效'},status=400)


@require_http_methods(['GET','PATCH'])
def inbox(request):
    return response(request)


@require_http_methods(['GET','PATCH'])
def center(request):
    return response(request,global_scope=True)
