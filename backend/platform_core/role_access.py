"""Role behavior and resource scope are evaluated together before taking their union."""
from contextlib import contextmanager
from contextvars import ContextVar
from django.core.exceptions import PermissionDenied
from django.db import transaction
from pipecloud.models import AccessRole, ApplicationMenu, UserProjectRole
from .models import AccountRole, RegistrationPolicy, RoleApplicationAccess, RoleScopePolicy


def default_role():
    from .initial_roles import get_or_initialize
    def create():
        import json
        from django.conf import settings
        data = json.loads((settings.BASE_DIR / 'initial_data/platform/v1/roles.json').read_text(encoding='utf-8'))['new_user']
        name, number = data['name'], 1
        while AccessRole.objects.filter(name=name).exists():
            number += 1;name = f'普通用户（注册默认 {number}）'
        role = AccessRole.objects.create(name=name, permissions=data['permissions'])
        RoleScopePolicy.objects.create(role=role)
        return RegistrationPolicy.objects.create(pk=1,default_role=role)
    return get_or_initialize(RegistrationPolicy,{'pk':1},create).default_role


_read_grants = ContextVar('read_grants', default=None)


@contextmanager
def permission_read():
    """One read operation only. Never inherit a snapshot across writes or requests."""
    if _read_grants.get() is not None:
        yield
        return
    token = _read_grants.set({})
    try:
        yield
    finally:
        _read_grants.reset(token)


def grants(user, project):
    pk = getattr(project, 'pk', project)
    cache = _read_grants.get()
    if cache is None or not user or not user.is_authenticated or not user.is_active:
        return grants_by_project(user, [project]).get(pk, [])
    key = (user.pk, pk)
    if key not in cache:
        cache[key] = grants_by_project(user, [project]).get(pk, [])
    return cache[key]


def preload_grants(user, projects):
    """Prime only the current read scope for a page spanning several projects."""
    cache = _read_grants.get()
    if cache is None or not user or not user.is_active or user.is_superuser: return
    missing = [pk for pk in projects if (user.pk, pk) not in cache]
    if missing:
        for pk, roles in grants_by_project(user, missing).items():
            cache[user.pk, pk] = roles


def scoped_codes(user, project, table):
    from pipecloud.services.rbac import PERMISSIONS
    return allowed_codes(user, project, PERMISSIONS, table)



def grants_by_project(user, projects=None):
    """Read one operation's role grants across applications without retaining authorization."""
    if not user or not user.is_authenticated or not user.is_active:
        return {}
    project_ids = None if projects is None else {getattr(project, 'pk', project) for project in projects}
    memberships = UserProjectRole.objects.filter(user=user)
    if project_ids is not None: memberships = memberships.filter(project_id__in=project_ids)
    legacy = {}
    for project_id, role_id in memberships.values_list('project_id', 'role_id'):
        legacy.setdefault(project_id, set()).add(role_id)
    global_ids = set(AccountRole.objects.filter(user=user).values_list('role_id', flat=True))
    role_ids = global_ids.union(*(legacy.values()))
    policies = {policy.role_id: policy for policy in RoleScopePolicy.objects.filter(role_id__in=role_ids)}
    all_ids = {pk for pk in global_ids if pk in policies and policies[pk].all_applications}
    query = RoleApplicationAccess.objects.filter(role_id__in=role_ids)
    if project_ids is not None: query = query.filter(project_id__in=project_ids)
    scopes = {}
    for scope in query: scopes.setdefault(scope.project_id, {})[scope.role_id] = scope
    if project_ids is None:
        project_ids = set(legacy) | {pk for pk, scope in scopes.items() if global_ids.intersection(scope)}
        if all_ids:
            from pipecloud.models import Project
            project_ids.update(Project.objects.values_list('pk', flat=True))
    roles = {role.pk: role for role in AccessRole.objects.filter(pk__in=role_ids)}
    result = {}
    for project_id in project_ids:
        scoped = scopes.get(project_id, {})
        selected_legacy = legacy.get(project_id, set()) - (policies.keys() - scoped.keys())
        selected = selected_legacy | (global_ids & scoped.keys()) | all_ids
        result[project_id] = [(roles[pk], None if pk in all_ids else scoped.get(pk))
                              for pk in sorted(selected) if pk in roles]
    return result


def group_tables(project, groups, *, cache=None):
    if not groups: return set()
    read = _read_grants.get()
    if cache is None:
        cache = {} if read is None else read.setdefault('groups', {})
    key = (project.pk, frozenset(groups))
    if key in cache: return cache[key]
    menu_key = ('menu', project.pk)
    if menu_key not in cache:
        cache[menu_key] = ApplicationMenu.objects.filter(project=project).values_list('nodes', flat=True).first() or []
    result = set()
    def walk(nodes, selected=False):
        for node in nodes:
            active = selected or node['id'] in groups
            if active and node.get('kind') == 'form': result.add(node['table_id'])
            walk(node.get('children', []), active)
    walk(cache[menu_key])
    cache[key] = result
    return result


def allows(user, project, code, table=None, whole=False):
    return code in allowed_codes(user, project, {code}, table, whole)


def allowed_codes(user, project, codes, table=None, whole=False, *, snapshot=None, group_cache=None):
    """One short-lived authorization snapshot; never cache grants across requests or writes."""
    if not user or not user.is_authenticated or not user.is_active: return set()
    codes = set(codes)
    if user.is_superuser: return codes
    result, groups = set(), group_cache
    if groups is None and _read_grants.get() is None: groups = {}
    for role, scope in grants(user, project) if snapshot is None else snapshot:
        matching = codes.intersection(role.permissions)
        if not matching: continue
        if scope is None or scope.all_forms:
            result.update(matching); continue
        if whole: continue
        if table is None or table.pk in scope.tables:
            result.update(matching); continue
        if table.pk in group_tables(project, scope.groups, cache=groups): result.update(matching)
    return result


def require(user, project, code, table=None, whole=False):
    if not allows(user, project, code, table, whole):
        raise PermissionDenied('没有访问该应用、层级或表单的权限')


def visible_ids(user, project, tables, *, snapshot=None, group_cache=None):
    if not user or not user.is_authenticated or not user.is_active: return []
    existing = set(tables.values_list('pk', flat=True))
    if user.is_superuser: return list(existing)
    result = set()
    groups = {} if group_cache is None else group_cache
    for role, scope in grants(user, project) if snapshot is None else snapshot:
        if 'form.view' not in role.permissions: continue
        if scope is None or scope.all_forms: return list(existing)
        result.update(set(scope.tables) | group_tables(project, scope.groups, cache=groups))
    return list(existing & result)


def filter_menu(user, project, nodes):
    if user and user.is_authenticated and user.is_active and user.is_superuser: return nodes
    snapshot = grants(user, project); group_cache = {}
    whole = 'form.view' in allowed_codes(user, project, {'form.view'}, whole=True, snapshot=snapshot, group_cache=group_cache)
    if whole: return nodes
    from .form_access import accessible
    ids = set(visible_ids(user, project, accessible(project), snapshot=snapshot, group_cache=group_cache))
    groups = {key for role, scope in snapshot if 'form.view' in role.permissions and scope for key in scope.groups}
    def walk(items, selected=False):
        result = []
        for node in items:
            if node['kind'] == 'form' and node['table_id'] in ids: result.append(node)
            elif node['kind'] == 'group':
                active = selected or node['id'] in groups
                children = walk(node.get('children', []), active)
                if children or active: result.append({**node, 'children': children})
            elif node['kind'] == 'dashboard' and whole: result.append(node)
        return result
    return walk(nodes)


def save_scopes(role, items, *, all_applications=False):
    from .form_access import accessible
    from pipecloud.models import Project
    if not isinstance(items, list): raise ValueError('应用授权格式无效')
    pending, seen = [], set()
    for item in items:
        if not isinstance(item, dict) or type(item.get('projectId')) is not int or item['projectId'] in seen:
            raise ValueError('应用授权重复或无效')
        project = Project.objects.filter(pk=item['projectId']).first()
        if not project: raise ValueError('应用不存在')
        seen.add(project.pk)
        groups, tables = item.get('groups', []), item.get('tables', [])
        if type(item.get('allForms')) is not bool or not isinstance(groups, list) or not isinstance(tables, list):
            raise ValueError('请选择全部表单或具体层级与表单')
        menu = ApplicationMenu.objects.filter(project=project).first()
        valid_groups = set()
        def collect(nodes):
            for node in nodes:
                if node['kind'] == 'group': valid_groups.add(node['id'])
                collect(node.get('children', []))
        collect(menu.nodes if menu else [])
        if any(not isinstance(key, str) or key not in valid_groups for key in groups): raise ValueError('层级不存在或不属于当前应用')
        valid_tables = set(accessible(project).values_list('pk', flat=True))
        if any(type(key) is not int or key not in valid_tables for key in tables): raise ValueError('表单不存在或不属于当前应用')
        pending.append(RoleApplicationAccess(role=role, project=project, all_forms=item['allForms'], groups=sorted(set(groups)), tables=sorted(set(tables))))
    RoleApplicationAccess.objects.filter(role=role).delete()
    RoleApplicationAccess.objects.bulk_create(pending)
    RoleScopePolicy.objects.update_or_create(role=role, defaults={'all_applications':all_applications})


def role_payload():
    from .preset_roles import ensure
    administrator = ensure()
    default = default_role()
    policies = {item.role_id:item for item in RoleScopePolicy.objects.all()}
    scopes = {}
    for scope in RoleApplicationAccess.objects.all(): scopes.setdefault(scope.role_id,[]).append(scope)
    return [{**item, 'default': item['id'] == default.pk, 'preset': 'administrator' if item['id'] == administrator.pk else None,
        'all_applications': bool(policies.get(item['id']) and policies[item['id']].all_applications), 'scoped': item['id'] in policies, 'applications': [
        {'projectId': scope.project_id, 'allForms': scope.all_forms, 'groups': scope.groups, 'tables': scope.tables}
        for scope in scopes.get(item['id'],[])]}
        for item in AccessRole.objects.values('id', 'name', 'permissions', 'builtin')]


@transaction.atomic
def set_default_role(role_id, previous_role_id):
    from django.core.exceptions import ValidationError
    default_role()
    policy = RegistrationPolicy.objects.select_for_update().get(pk=1)
    if type(role_id) is not int or type(previous_role_id) is not int or policy.default_role_id != previous_role_id:
        raise ValidationError('新用户默认角色已变化，请刷新后重试')
    role = AccessRole.objects.get(pk=role_id)
    policy.default_role = role
    policy.save(update_fields=['default_role'])
    return role
