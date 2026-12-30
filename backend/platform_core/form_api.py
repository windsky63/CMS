"""Shared JSON, permissions and mutation context for CMS form endpoints."""
import json
from functools import wraps

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import DatabaseError
from django.http import JsonResponse

from pipecloud.services.business_tables import TableError
from pipecloud.services.rbac import form_permission
from .context import Context
from .record_context import mutation


def form_api(methods, *, permission=None):
    def decorate(function):
        @wraps(function)
        def wrapped(request, *args, **kwargs):
            if request.method not in methods:
                return JsonResponse({'error': '请求方法不支持'}, status=405)
            try:
                code = permission or form_permission(function.__name__, request.method)
                from platform_core.role_access import permission_read
                with permission_read():
                    context = Context.from_request(request, code)
                    from .role_access import require
                    from .form_access import resolve
                    table_id = kwargs.get('table_id')
                    if table_id:
                        require(context.user, context.project, code, resolve(context.project, table_id))
                    elif request.method != 'GET' and code.startswith('form.'):
                        require(context.user, context.project, code, whole=True)
                body = json.loads(request.body or '{}')
                if not isinstance(body, dict):
                    raise TableError('请求内容无效')
                with mutation(context.user, context.project, source='http'):
                    result = function(request, context.project, body, *args, **kwargs)
                    return JsonResponse(result, json_dumps_params={'ensure_ascii': False})
            except PermissionDenied as exc:
                return JsonResponse({'error': str(exc)}, status=403)
            except ObjectDoesNotExist:
                return JsonResponse({'error': '表或记录不存在'}, status=404)
            except ValidationError as exc:
                return JsonResponse({'error': '；'.join(exc.messages)}, status=400)
            except TableError as exc:
                return JsonResponse({'error': str(exc)}, status=400)
            except (ValueError, TypeError, DatabaseError):
                return JsonResponse({'error': '请求数据无效、键重复或记录仍被关联'}, status=400)
        return wrapped
    return decorate
