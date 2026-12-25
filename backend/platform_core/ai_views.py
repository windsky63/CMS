import json
from django.core.exceptions import PermissionDenied,ValidationError,ObjectDoesNotExist
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from .context import Context
from .ai_tools import confirm, cancel


@require_POST
def confirm_plan(request,plan_id):
    try:
        ctx=Context.from_request(request,'assistant.use')
        return JsonResponse(confirm(ctx,plan_id))
    except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
    except ObjectDoesNotExist:return JsonResponse({'error':'计划不存在或不属于当前用户'},status=404)
    except (ValidationError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)


@require_POST
def cancel_plan(request,plan_id):
    try:
        return JsonResponse(cancel(Context.from_request(request,'assistant.use'),plan_id))
    except PermissionDenied as exc:return JsonResponse({'error':str(exc)},status=403)
    except ObjectDoesNotExist:return JsonResponse({'error':'计划不存在或不属于当前用户'},status=404)
    except (ValidationError,ValueError,TypeError) as exc:return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
