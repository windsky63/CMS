from django.http import JsonResponse
from django.views.decorators.http import require_GET
from .registry import installed, API_VERSION

@require_GET
def catalog(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({'error': '请先登录'}, status=401)
    return JsonResponse({'api_version': API_VERSION, 'plugins': [
        {'id': p.id, 'version': p.version, 'apiVersion': p.api_version, 'requires': p.requires,
         'fieldControls': [{'id': key, 'baseType': value['base_type']} for key, value in p.field_controls.items()]} for p in installed()]})


from django.views.decorators.http import require_http_methods
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from dataclasses import asdict
import json
from .registry import discover
from .models import PluginPlan, Delivery, DeliveryAttempt, WorkerHeartbeat
from .lifecycle import propose


@require_http_methods(['GET', 'POST'])
def form_sharing(request, table_id):
    from .context import Context
    from .form_access import set_share
    from .models import FormShare
    from pipecloud.models import BusinessTable
    from pipecloud.services.rbac import require_permission
    from django.core.exceptions import PermissionDenied, ObjectDoesNotExist
    try:
        context = Context.from_request(request, 'form.design')
        table = BusinessTable.objects.get(pk=table_id, project=context.project)
        from .role_access import require
        require(context.user, context.project, 'form.design', table)
        if request.method == 'POST':
            body = json.loads(request.body)
            if not isinstance(body, dict): raise ValidationError('请求必须是对象')
            set_share(context.project, context.user, table_id, body)
        return JsonResponse({'shares': list(FormShare.objects.filter(table_id=table_id).values('project_id', 'mode', 'revision'))})
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist:
        return JsonResponse({'error': '应用或所属表单不存在'}, status=404)
    except (ValidationError, ValueError, TypeError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)


@require_http_methods(['GET', 'POST'])
def management(request):
    if not request.user.is_authenticated or not request.user.is_active or not request.user.is_superuser:
        return JsonResponse({'error': '需要系统管理员权限'}, status=403)
    if request.method == 'POST':
        try:
            body = json.loads(request.body)
            if not isinstance(body, dict): raise ValidationError('请求格式无效')
            plan = propose(body.get('enabled'), request.user)
            return JsonResponse({'plan_id': plan.pk, 'restart_required': True}, status=201)
        except (ValueError, TypeError, ValidationError) as exc:
            return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else '请求无效'}, status=400)
    return JsonResponse({
        'plugins': [asdict(p) for p in discover().values()],
        'enabled': [p.id for p in installed()],
        'plans': list(PluginPlan.objects.order_by('-id').values('id', 'enabled', 'actor__username', 'status', 'created_at', 'applied_at')[:20]),
        'events': list(Delivery.objects.values('status').annotate(count=Count('id'))),
        'workers': list(WorkerHeartbeat.objects.order_by('-last_seen').values('worker_id','last_seen','processed')[:20]),
        'recent_failures': list(DeliveryAttempt.objects.exclude(error='').order_by('-id').values('delivery_id','status','error','created_at')[:20]),
    })


@require_http_methods(['GET','PATCH'])
def configuration(request, plugin_id):
    from . import configuration as service
    from .context import Context
    from django.core.exceptions import PermissionDenied, ObjectDoesNotExist
    if not request.user.is_authenticated or not request.user.is_active: return JsonResponse({'error':'请先登录'},status=401)
    try:
        project = Context.from_request(request, None).project
        if request.method=='PATCH':
            body=json.loads(request.body)
            if not isinstance(body,dict): raise ValidationError('配置请求无效')
            service.save(project,request.user,plugin_id,body)
        return JsonResponse(service.read(project,request.user,plugin_id))
    except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
    except ObjectDoesNotExist:return JsonResponse({'error':'应用或插件配置不存在'},status=404)
    except (ValidationError,ValueError,TypeError) as exc:
        return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else '请求无效'},status=400)
