import json
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import FileResponse, JsonResponse
from django.views.decorators.http import require_http_methods
from .context import Context
from . import files


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def view(request, **kwargs):
            try:
                ctx = Context.from_request(request, None)
                body = json.loads(request.body or '{}') if request.content_type == 'application/json' else request.POST
                if getattr(request, 'private_upload_error', None): raise ValidationError(request.private_upload_error)
                if not isinstance(body, dict) and not hasattr(body, 'getlist'): raise ValidationError('请求必须是对象')
                result = fn(request, ctx, body, **kwargs)
                return result if isinstance(result, FileResponse) else JsonResponse(result)
            except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
            except ObjectDoesNotExist: return JsonResponse({'error': '文件或记录不存在'}, status=404)
            except FileNotFoundError: return JsonResponse({'error': '文件内容缺失，请联系管理员'}, status=404)
            except (ValidationError, ValueError, TypeError) as exc:
                return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)}, status=400)
        return view
    return decorate


@endpoint(['GET', 'POST'])
def collection(request, ctx, body):
    if request.method == 'POST':
        return {'file': files.upload(ctx, request.FILES.get('file'), table_id=body.get('table_id'))}
    return files.listing(ctx, request.GET.get('page', 1), request.GET.get('table_id'), request.GET.get('deleted') == 'true')


@endpoint(['GET', 'POST', 'DELETE'])
def detail(request, ctx, body, file_id):
    if request.method == 'POST':
        revision = int(body.get('revision', 0))
        return {'file': files.upload(ctx, request.FILES.get('file'), file_id, revision)}
    if request.method == 'DELETE':
        return {'file': files.change_deleted(ctx, file_id, body.get('revision'))}
    item = files.get(ctx, file_id, include_deleted=True)
    return {'file': files.payload(item), 'versions': list(item.versions.order_by('-number').values('number', 'name', 'size', 'sha256', 'content_type', 'created_at', 'created_by__username'))}


@endpoint(['POST'])
def restore(request, ctx, body, file_id):
    return {'file': files.change_deleted(ctx, file_id, body.get('revision'), deleted=False)}


@endpoint(['POST', 'DELETE'])
def reference(request, ctx, body, file_id):
    return {'file': files.link(ctx, file_id, body.get('row_id'), body.get('field'), remove=request.method == 'DELETE')}


@endpoint(['GET'])
def content(request, ctx, body, file_id):
    number = request.GET.get('version')
    version, stream = files.download(ctx, file_id, int(number) if number else None)
    response = FileResponse(stream, as_attachment=True, filename=version.name, content_type=version.content_type)
    response['Content-Length'] = str(version.size)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response
