"""Role behavior and resource scope are evaluated together before taking their union."""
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


def grants(user, project):
    if not user or not user.is_authenticated or not user.is_active:
        return []
    legacy = set(UserProjectRole.objects.filter(user=user, project=project).values_list('role_id', flat=True))
    global_ids = set(AccountRole.objects.filter(user=user).values_list('role_id', flat=True))
    scopes = {scope.role_id: scope for scope in RoleApplicationAccess.objects.filter(project=project, role_id__in=legacy | global_ids)}
    restricted = set(RoleScopePolicy.objects.filter(role_id__in=legacy).values_list('role_id', flat=True))
    legacy -= restricted - scopes.keys()
    all_ids = set(RoleScopePolicy.objects.filter(role_id__in=global_ids, all_applications=True).values_list('role_id',flat=True))
    return [(role, None if role.pk in all_ids else scopes.get(role.pk)) for role in AccessRole.objects.filter(pk__in=legacy | (global_ids & scopes.keys()) | all_ids)]


def group_tables(project, groups):
    if not groups: return set()
    menu = ApplicationMenu.objects.filter(project=project).first()
    result = set()
    def walk(nodes, selected=False):
        for node in nodes:
            active = selected or node['id'] in groups
            if active and node.get('kind') == 'form': result.add(node['table_id'])
            walk(node.get('children', []), active)
    walk(menu.nodes if menu else [])
    return result


def allows(user, project, code, table=None, whole=False):
    return code in allowed_codes(user, project, {code}, table, whole)


def allowed_codes(user, project, codes, table=None, whole=False, *, snapshot=None, group_cache=None):
    """One short-lived authorization snapshot; never cache grants across requests or writes."""
    if not user or not user.is_authenticated or not user.is_active: return set()
    codes = set(codes)
    if user.is_superuser: return codes
    result, groups = set(), group_cache if group_cache is not None else {}
    for role, scope in grants(user, project) if snapshot is None else snapshot:
        matching = codes.intersection(role.permissions)
        if not matching: continue
        if scope is None or scope.all_forms:
            result.update(matching); continue
        if whole: continue
        if table is None or table.pk in scope.tables:
            result.update(matching); continue
        key = frozenset(scope.groups)
        if key not in groups: groups[key] = group_tables(project, scope.groups)
        if table.pk in groups[key]: result.update(matching)
    return result


def require(user, project, code, table=None, whole=False):
    if not allows(user, project, code, table, whole):
        raise PermissionDenied('没有访问该应用、层级或表单的权限')


def visible_ids(user, project, tables):
    if not user or not user.is_authenticated or not user.is_active: return []
    existing = set(tables.values_list('pk', flat=True))
    if user.is_superuser: return list(existing)
    result = set()
    for role, scope in grants(user, project):
        if 'form.view' not in role.permissions: continue
        if scope is None or scope.all_forms: return list(existing)
        result.update(set(scope.tables) | group_tables(project, scope.groups))
    return list(existing & result)


def filter_menu(user, project, nodes):
    if allows(user, project, 'form.view', whole=True): return nodes
    from .form_access import accessible
    ids = set(visible_ids(user, project, accessible(project)))
    groups = {key for role, scope in grants(user, project) if 'form.view' in role.permissions and scope for key in scope.groups}
    def walk(items, selected=False):
        result = []
        for node in items:
            if node['kind'] == 'form' and node['table_id'] in ids: result.append(node)
            elif node['kind'] == 'group':
                active = selected or node['id'] in groups
                children = walk(node.get('children', []), active)
                if children or active: result.append({**node, 'children': children})
            elif node['kind'] == 'dashboard' and allows(user, project, 'form.view', whole=True): result.append(node)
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
