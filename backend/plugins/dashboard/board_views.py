import json
from functools import wraps
from django.core.exceptions import ValidationError,PermissionDenied,ObjectDoesNotExist
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from platform_core.context import Context
from platform_core.models import ConfigurationAudit
from .services import boards


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def view(request,project_id):
            try:
                from pipecloud.models import Project
                if not request.user.is_authenticated or not request.user.is_active:raise PermissionDenied('请先登录')
                ctx=Context(request.user,Project.objects.get(pk=project_id))
                body=json.loads(request.body or '{}') if request.method!='GET' else {}
                if not isinstance(body,dict):raise ValidationError('请求必须是对象')
                return JsonResponse(fn(ctx,body,request))
            except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
            except ObjectDoesNotExist:return JsonResponse({'error':'看板资源不存在'},status=404)
            except (ValidationError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
        return view
    return decorate


@endpoint(['GET','PUT','POST'])
def board(ctx,body,request):return boards.save(ctx,body) if request.method=='PUT' else boards.results(ctx,body)


@endpoint(['POST'])
def drill(ctx,body,request):return boards.drill(ctx,body)


@endpoint(['GET','POST'])
def history(ctx,body,request):
    boards.read(ctx)
    from pipecloud.services.rbac import require_permission
    require_permission(ctx.user,ctx.project,'dashboard.edit')
    if request.method=='POST':return boards.save(ctx,body,restore=True)
    return {'versions':list(ConfigurationAudit.objects.filter(configuration__project=ctx.project,configuration__plugin_id='dashboard').order_by('-id').values('id','actor__username','created_at','current')[:50])}
