import json
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from platform_core.context import Context
from . import workflow


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request, **kwargs):
            try:
                return JsonResponse(fn(request, Context.from_request(request, None), **kwargs))
            except PermissionDenied as exc:
                return JsonResponse({'error': str(exc)}, status=403)
            except ObjectDoesNotExist:
                return JsonResponse({'error': '文件或任务不存在，或不可访问'}, status=404)
            except (ValidationError, ValueError, TypeError) as exc:
                return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
        return wrapped
    return decorate


@endpoint(['POST'])
def upload(request, ctx):
    return workflow.upload(ctx, request.FILES.getlist('files'),
                           json.loads(request.POST['units']) if 'units' in request.POST else None,
                           json.loads(request.POST.get('options', '{}')))


@endpoint(['GET'])
def result(request, ctx, job_id):
    return workflow.result(ctx, job_id, request.GET)
