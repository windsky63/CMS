import ipaddress
import json
from functools import wraps
from time import monotonic
import uuid

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, RequestDataTooBig, ValidationError
from django.db import DatabaseError
from django.db.models import Prefetch
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import services
from .models import APIAudit, APIKey, APIKeyGrant
from .schema import document


def body(request):
    if int(request.META.get('CONTENT_LENGTH') or 0) > 65536:
        raise ValidationError('请求内容最多64KB')
    if len(request.body) > 65536:
        raise ValidationError('请求内容最多64KB')
    if request.body and request.content_type != 'application/json':
        raise ValidationError('请使用 application/json')
    value = json.loads(request.body or '{}')
    if not isinstance(value, dict):
        raise ValidationError('请求内容必须是JSON对象')
    return value


def message(exc):
    return '；'.join(exc.messages) if isinstance(exc, ValidationError) else str(exc)


def management(methods):
    def decorate(fn):
        @wraps(fn)
        def wrapped(request, **kwargs):
            try:
                services.require_admin(request.user)
                if request.method not in methods:
                    return JsonResponse({'error': '请求方法不支持'}, status=405)
                result = fn(request, body(request) if request.method != 'GET' else {}, **kwargs)
                response = JsonResponse(result, json_dumps_params={'ensure_ascii': False})
            except services.APIError as exc:
                response = JsonResponse({'error': exc.message}, status=exc.status)
            except PermissionDenied as exc:
                response = JsonResponse({'error': str(exc)}, status=403)
            except ObjectDoesNotExist:
                response = JsonResponse({'error': '密钥、账户或授权资源不存在'}, status=404)
            except (ValidationError, RequestDataTooBig, ValueError, TypeError, UnicodeError, RecursionError) as exc:
                response = JsonResponse({'error': message(exc) if isinstance(exc, ValidationError) else '请求内容无效'}, status=400)
            response['Cache-Control'] = 'private, no-store'
            return response
        return wrapped
    return decorate


@management(['GET', 'POST'])
def keys(request, payload):
    if request.method == 'POST':
        key, token = services.create_key(request.user, payload)
        return {'key': services.serialize(key), 'secret': token}
    grants = APIKeyGrant.objects.select_related('project', 'table').order_by('project_id', 'table_id')
    keys = APIKey.objects.select_related('actor').prefetch_related(
        Prefetch('grants', queryset=grants, to_attr='serialized_grants')).order_by('-created_at')
    return {'keys': [services.serialize(key) for key in keys]}


@management(['PATCH'])
def key_detail(request, payload, key_id):
    return {'key': services.serialize(services.change_status(request.user, key_id, payload))}


@management(['POST'])
def rotate(request, payload, key_id):
    key, token = services.rotate_key(request.user, key_id, payload)
    return {'key': services.serialize(key), 'secret': token}


@management(['GET'])
def options(request, payload):
    raw = request.GET.get('actor_id')
    return services.options(request.user, int(raw) if raw is not None else None)


@management(['GET'])
def audit(request, payload):
    entries = APIAudit.objects.select_related('key', 'actor')
    if request.GET.get('key_id'):
        entries = entries.filter(key_id=uuid.UUID(request.GET['key_id']))
    return {'entries': [{'id': entry.pk, 'key_name': entry.key.name if entry.key else None,
                         'key_id': str(entry.key_id) if entry.key_id else None,
                         'actor': entry.actor.get_username() if entry.actor else None,
                         'event': entry.event, 'method': entry.method, 'path': entry.path,
                         'status_code': entry.status_code, 'reason': entry.reason,
                         'request_id': str(entry.request_id), 'created_at': entry.created_at,
                         'duration_ms': entry.duration_ms} for entry in entries[:200]]}


@management(['GET'])
def schema(request, payload):
    return document()


def external(methods):
    """Explicit authentication boundary, independent of Django browser sessions."""
    def decorate(fn):
        @wraps(fn)
        def wrapped(request, **kwargs):
            started, request_id, reason = monotonic(), uuid.uuid4(), ''
            try:
                key = services.authenticate(request)
                for value in kwargs.values():
                    services.identifier(value)
                if request.method not in methods:
                    raise services.APIError(405, 'method_not_allowed', '请求方法不支持')
                if request.GET:
                    raise ValidationError('不接受URL查询参数；密钥放在Authorization头，查询条件放在JSON请求体')
                result = fn(request, key, body(request) if request.method == 'POST' else {}, **kwargs)
                response = JsonResponse(result, json_dumps_params={'ensure_ascii': False})
            except services.APIError as exc:
                reason = exc.code
                response = JsonResponse({'code': exc.code, 'message': exc.message, 'request_id': str(request_id)}, status=exc.status)
                if exc.retry_after is not None:
                    response['Retry-After'] = str(exc.retry_after)
            except PermissionDenied:
                reason = 'permission_denied'
                response = JsonResponse({'code': reason, 'message': '没有访问权限', 'request_id': str(request_id)}, status=403)
            except ObjectDoesNotExist:
                reason = 'not_found'
                response = JsonResponse({'code': reason, 'message': '资源不存在或不可访问', 'request_id': str(request_id)}, status=404)
            except (ValidationError, RequestDataTooBig, ValueError, TypeError, UnicodeError, RecursionError):
                reason = 'invalid_request'
                response = JsonResponse({'code': reason, 'message': '查询参数无效，请检查字段、分页及筛选格式', 'request_id': str(request_id)}, status=400)
            except DatabaseError:
                reason = 'service_unavailable'
                response = JsonResponse({'code': reason, 'message': '服务暂不可用', 'request_id': str(request_id)}, status=503)
            key = getattr(request, 'integration_key', None)
            try:
                ip = str(ipaddress.ip_address(request.META.get('REMOTE_ADDR', '')))
            except ValueError:
                ip = None
            try:
                APIAudit.objects.create(key=key, actor=key.actor if key else None, event=fn.__name__,
                    request_id=request_id, method=request.method[:10], path=request.path[:512],
                    project_id_value=kwargs.get('project_id') if 0 < kwargs.get('project_id', 0) < 2**63 else None,
                    table_id_value=kwargs.get('table_id') if 0 < kwargs.get('table_id', 0) < 2**63 else None,
                    status_code=response.status_code, reason=reason, ip_address=ip,
                    duration_ms=max(0, int((monotonic() - started) * 1000)))
            except DatabaseError:
                response = JsonResponse({'code': 'service_unavailable', 'message': '服务暂不可用', 'request_id': str(request_id)}, status=503)
            response['X-Request-ID'] = str(request_id)
            response['Cache-Control'] = 'private, no-store'
            if response.status_code == 401:
                response['WWW-Authenticate'] = 'Bearer'
            if response.status_code == 405:
                response['Allow'] = ', '.join(methods)
            return response
        wrapped = csrf_exempt(wrapped)
        wrapped.external_api = True
        return wrapped
    return decorate


@external(['GET'])
def external_applications(request, key, payload):
    return services.applications(key)


@external(['GET'])
def external_tables(request, key, payload, project_id):
    return services.tables(key, project_id)


@external(['GET'])
def external_table(request, key, payload, project_id, table_id):
    services.require_scope(key, 'tables.read')
    return {'table': services.table_payload(services.authorized(key, project_id, table_id), table_id)}


@external(['POST'])
def external_query(request, key, payload, project_id, table_id):
    return services.query_records(key, project_id, table_id, payload)


@external(['GET'])
def external_schema(request, key, payload):
    return document()

