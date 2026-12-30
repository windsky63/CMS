"""Read-only integration credentials, with explicit grants and live role checks."""
from platform_core.role_access import permission_read
import hashlib
import re
import secrets
import uuid

from django.contrib.auth import get_user_model
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.dateparse import parse_datetime

from pipecloud.models import Project
from platform_core import data
from platform_core.applications import application_plugin
from platform_core.form_access import accessible, resolve
from platform_core.role_access import require
from .models import APIAudit, APIKey, APIKeyGrant


SCOPES = {'applications.read': '查询授权应用', 'tables.read': '查询授权表单结构', 'records.read': '查询授权记录'}
TOKEN = re.compile(r'cms_([0-9a-f]{32})\.[A-Za-z0-9_-]{43}\Z')


class APIError(Exception):
    def __init__(self, status, code, message, *, retry_after=None):
        self.status, self.code, self.message = status, code, message
        self.retry_after = retry_after
        super().__init__(message)


def require_admin(user):
    if not user.is_authenticated or not user.is_active or not user.is_superuser:
        raise PermissionDenied('需要系统管理员权限')


def identifier(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValidationError('资源编号无效')
    return value


def expiry(kind, raw):
    if kind == 'permanent':
        if raw is not None:
            raise ValidationError('永久密钥不能设置到期时间')
        return None
    if kind != 'temporary' or not isinstance(raw, str):
        raise ValidationError('请选择永久或临时密钥；临时密钥必须设置到期时间')
    try:
        value = parse_datetime(raw)
    except ValueError as exc:
        raise ValidationError('到期时间无效') from exc
    if value is None or timezone.is_naive(value) or value <= timezone.now():
        raise ValidationError('到期时间必须是带时区的未来时间')
    return value


@permission_read()
def live_context(actor, project, table_id=None):
    if actor is None or not actor.is_active or actor.is_superuser:
        raise PermissionDenied('调用账户不可用，请绑定启用的非系统管理员账户')
    application_plugin(project)
    require(actor, project, 'project.view')
    if table_id is not None:
        table = resolve(project, table_id)
        require(actor, project, 'form.view', table)
    return data.DataContext(actor, project, 'open_api')


def serialize(key):
    now = timezone.now()
    grants = getattr(key, 'serialized_grants', None)
    if grants is None:
        grants = key.grants.select_related('project', 'table').order_by('project_id', 'table_id')
    return {
        'id': str(key.pk), 'name': key.name, 'purpose': key.purpose,
        'masked': f'cms_{key.pk.hex[:8]}…', 'kind': key.kind,
        'status': key.status, 'expired': bool(key.expires_at and now >= key.expires_at),
        'expires_at': key.expires_at, 'actor_id': key.actor_id,
        'actor_name': key.actor.get_username() if key.actor else '已删除账户',
        'scopes': key.scopes, 'rate_limit': key.rate_limit,
        'created_at': key.created_at, 'last_used_at': key.last_used_at,
        'revision': key.revision,
        'grants': [{'project_id': grant.project_id, 'project_name': grant.project.project_name,
                    'table_id': grant.table_id, 'table_name': grant.table.name}
                   for grant in grants],
    }


def management_audit(key, manager, event):
    APIAudit.objects.create(key=key, actor=manager, event=event, status_code=200)


def issue(manager, values, grants):
    key = APIKey(id=uuid.uuid4(), created_by=manager, **values)
    token = f'cms_{key.pk.hex}.{secrets.token_urlsafe(32)}'
    key.digest = hashlib.sha256(token.encode('ascii')).hexdigest()
    key.save()
    APIKeyGrant.objects.bulk_create([APIKeyGrant(key=key, project_id=p, table_id=t) for p, t in grants])
    management_audit(key, manager, 'created')
    return key, token


@transaction.atomic
def create_key(manager, body):
    require_admin(manager)
    if set(body) - {'name', 'purpose', 'actor_id', 'kind', 'expires_at', 'scopes', 'rate_limit', 'grants'}:
        raise ValidationError('包含不支持的密钥配置')
    name, purpose = body.get('name'), body.get('purpose', '')
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 120 or not isinstance(purpose, str) or len(purpose) > 500:
        raise ValidationError('请填写名称（最多120字）和用途（最多500字）')
    actor = get_user_model().objects.get(pk=identifier(body.get('actor_id')), is_active=True, is_superuser=False)
    expires_at = expiry(body.get('kind'), body.get('expires_at'))
    scopes = body.get('scopes')
    if not isinstance(scopes, list) or not scopes or any(not isinstance(item, str) or item not in SCOPES for item in scopes) or len(set(scopes)) != len(scopes):
        raise ValidationError('请选择有效的只读接口权限')
    rate = body.get('rate_limit', 60)
    if type(rate) is not int or not 1 <= rate <= 60000:
        raise ValidationError('每分钟调用次数应为1至60000')
    raw = body.get('grants')
    if not isinstance(raw, list) or not 1 <= len(raw) <= 500:
        raise ValidationError('请明确授权1至500个应用/表单组合')
    grants = set()
    for grant in raw:
        if not isinstance(grant, dict) or set(grant) != {'project_id', 'table_id'}:
            raise ValidationError('表单授权格式无效')
        project_id, table_id = identifier(grant['project_id']), identifier(grant['table_id'])
        grants.add((project_id, table_id))
    if len(grants) != len(raw):
        raise ValidationError('表单授权不能重复')
    projects = Project.objects.in_bulk({project_id for project_id, _ in grants})
    for project_id, table_id in sorted(grants):
        if project_id not in projects:
            raise Project.DoesNotExist()
        live_context(actor, projects[project_id], table_id)
    return issue(manager, dict(name=name.strip(), purpose=purpose, actor=actor, kind=body['kind'],
                              expires_at=expires_at, scopes=scopes, rate_limit=rate), sorted(grants))


def locked_key(manager, key_id, body):
    require_admin(manager)
    key = APIKey.objects.select_for_update().get(pk=key_id)
    if type(body.get('revision')) is not int or body['revision'] != key.revision:
        raise APIError(409, 'revision_conflict', '密钥配置已变化，请刷新')
    if key.status == 'revoked':
        raise ValidationError('已撤销的密钥不能恢复或轮换，请重新创建')
    return key


@transaction.atomic
def change_status(manager, key_id, body):
    if set(body) != {'status', 'revision'} or body.get('status') not in ('active', 'disabled', 'revoked'):
        raise ValidationError('密钥状态无效')
    key = locked_key(manager, key_id, body)
    if key.expires_at and key.expires_at <= timezone.now() and body['status'] == 'active':
        raise ValidationError('临时密钥已到期，请重新创建')
    key.status = body['status']
    key.revision += 1
    if key.status == 'revoked':
        key.revoked_at = timezone.now()
    key.save(update_fields=['status', 'revision', 'revoked_at'])
    management_audit(key, manager, key.status)
    return key


@transaction.atomic
def rotate_key(manager, key_id, body):
    if set(body) != {'revision'}:
        raise ValidationError('轮换参数无效')
    old = locked_key(manager, key_id, body)
    if old.status != 'active' or (old.expires_at and old.expires_at <= timezone.now()):
        raise ValidationError('仅启用且未过期的密钥可以轮换')
    loaded_grants = list(old.grants.select_related('project'))
    if not loaded_grants:
        raise ValidationError('授权资源已不存在，请重新创建')
    for grant in loaded_grants:
        live_context(old.actor, grant.project, grant.table_id)
    grants = [(grant.project_id, grant.table_id) for grant in loaded_grants]
    new, token = issue(manager, {name: getattr(old, name) for name in
                               ('name', 'purpose', 'actor', 'kind', 'expires_at', 'scopes', 'rate_limit')}, grants)
    old.status, old.revoked_at, old.revision = 'revoked', timezone.now(), old.revision + 1
    old.save(update_fields=['status', 'revoked_at', 'revision'])
    management_audit(old, manager, 'rotated')
    return new, token


def authenticate(request):
    """Only a header credential authenticates this boundary; never use session fallback."""
    raw = request.headers.get('Authorization', '')
    scheme, separator, token = raw.partition(' ')
    match = TOKEN.fullmatch(token) if separator and scheme.lower() == 'bearer' else None
    if not match:
        raise APIError(401, 'invalid_key', '需要有效的接口密钥')
    with transaction.atomic():
        key = APIKey.objects.select_for_update().filter(pk=uuid.UUID(hex=match[1])).first()
        if key is None or not constant_time_compare(key.digest, hashlib.sha256(token.encode('ascii')).hexdigest()):
            raise APIError(401, 'invalid_key', '需要有效的接口密钥')
        request.integration_key = key
        now = timezone.now()
        if key.status != 'active' or (key.expires_at and now >= key.expires_at):
            raise APIError(401, 'invalid_key', '需要有效的接口密钥')
        if key.actor is None or not key.actor.is_active or key.actor.is_superuser:
            raise APIError(401, 'invalid_key', '需要有效的接口密钥')
        if key.window_start is None or (now - key.window_start).total_seconds() >= 60:
            key.window_start, key.window_count = now, 0
        if key.window_count >= key.rate_limit:
            remaining = max(1, 60 - int((now - key.window_start).total_seconds()))
            raise APIError(429, 'rate_limited', '调用频率已超过该密钥的每分钟限额', retry_after=remaining)
        key.window_count += 1
        key.last_used_at = now
        key.save(update_fields=['window_start', 'window_count', 'last_used_at'])
    return key


def require_scope(key, scope):
    if scope not in key.scopes:
        raise APIError(403, 'scope_denied', '密钥未获得此接口权限')


def authorized(key, project_id, table_id):
    grant = key.grants.select_related('project').filter(project_id=project_id, table_id=table_id).first()
    if grant is None:
        raise APIError(404, 'not_found', '资源不存在或不可访问')
    return authorized_grant(key, grant)


def authorized_grant(key, grant):
    """Recheck live access for an explicit grant already loaded by this request."""
    try:
        return live_context(key.actor, grant.project, grant.table_id)
    except (PermissionDenied, ObjectDoesNotExist, ValidationError) as exc:
        raise APIError(404, 'not_found', '资源不存在或不可访问') from exc


def table_payload(ctx, table_id):
    table = resolve(ctx.project, table_id)
    # Reuse public field/dictionary normalization without returning internal permission metadata.
    description = data.describe(ctx, table, count_rows=False)
    return {name: description[name] for name in ('id', 'name', 'revision', 'fields')}


def applications(key):
    require_scope(key, 'applications.read')
    result = {}
    for grant in key.grants.select_related('project'):
        try:
            authorized_grant(key, grant)
        except APIError:
            continue
        result[grant.project_id] = {'id': grant.project_id, 'name': grant.project.project_name}
    return {'applications': sorted(result.values(), key=lambda item: item['id'])}


def tables(key, project_id):
    require_scope(key, 'tables.read')
    result = []
    for grant in key.grants.select_related('project').filter(project_id=project_id).order_by('table_id'):
        try:
            ctx = authorized_grant(key, grant)
        except APIError:
            continue
        result.append(table_payload(ctx, grant.table_id))
    if not result:
        raise APIError(404, 'not_found', '资源不存在或不可访问')
    return {'tables': result}


def query_records(key, project_id, table_id, spec):
    require_scope(key, 'records.read')
    ctx = authorized(key, project_id, table_id)
    if set(spec) - {'filter', 'sort', 'fields', 'page', 'page_size', 'cursor'}:
        raise ValidationError('只支持普通分页查询；关联展开、聚合及其他选项未开放')
    result = data.query(ctx, table_id, spec)
    result['table'] = table_payload(ctx, table_id)
    # Attachment/member display metadata belongs to separate, currently private resources.
    result['rows'] = [{name: record[name] for name in ('id', 'values', 'revision', 'state')} for record in result['rows']]
    return result


def options(manager, actor_id=None):
    require_admin(manager)
    users = get_user_model().objects.filter(is_active=True, is_superuser=False).order_by('username')
    result = {'users': list(users.values('id', 'username')), 'scopes': [{'value': key, 'title': title} for key, title in SCOPES.items()], 'applications': []}
    if actor_id is None:
        return result
    actor = users.get(pk=identifier(actor_id))
    for project in Project.objects.order_by('id'):
        try:
            live_context(actor, project)
            available = list(accessible(project, actor).order_by('id').values('id', 'name'))
        except (PermissionDenied, ObjectDoesNotExist, ValidationError):
            continue
        if available:
            result['applications'].append({'id': project.pk, 'name': project.project_name, 'tables': available})
    return result

