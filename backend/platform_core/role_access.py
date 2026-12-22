"""Role behavior and resource scope are evaluated together before taking their union."""
from django.core.exceptions import PermissionDenied
from pipecloud.models import AccessRole, ApplicationMenu, UserProjectRole
from .models import AccountRole, RegistrationPolicy, RoleApplicationAccess, RoleScopePolicy


def default_role():
    policy = RegistrationPolicy.objects.select_related('default_role').filter(pk=1).first()
    if policy:
        return policy.default_role
    name, number = '普通用户', 1
    while AccessRole.objects.filter(name=name).exists():
        number += 1
        name = f'普通用户（注册默认 {number}）'
    role = AccessRole.objects.create(name=name, permissions=['project.view', 'form.view'])
    RoleScopePolicy.objects.create(role=role)
    policy, _ = RegistrationPolicy.objects.get_or_create(pk=1, defaults={'default_role': role})
    return policy.default_role


def grants(user, project):
    if not user or not user.is_authenticated or not user.is_active:
        return []
    legacy = set(UserProjectRole.objects.filter(user=user, project=project).values_list('role_id', flat=True))
    global_ids = set(AccountRole.objects.filter(user=user).values_list('role_id', flat=True))
    scopes = {scope.role_id: scope for scope in RoleApplicationAccess.objects.filter(project=project, role_id__in=legacy | global_ids)}
    restricted = set(RoleScopePolicy.objects.filter(role_id__in=legacy).values_list('role_id', flat=True))
    legacy -= restricted - scopes.keys()
    return [(role, scopes.get(role.pk)) for role in AccessRole.objects.filter(pk__in=legacy | (global_ids & scopes.keys()))]


def group_tables(project, groups):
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
    if not user or not user.is_authenticated or not user.is_active: return False
    if user.is_superuser: return True
    for role, scope in grants(user, project):
        if code not in role.permissions: continue
        if scope is None or scope.all_forms: return True
        if whole: continue
        if table is None or table.pk in set(scope.tables) | group_tables(project, scope.groups): return True
    return False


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


def save_scopes(role, items):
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
    RoleScopePolicy.objects.get_or_create(role=role)


def role_payload():
    default = default_role()
    return [{**item, 'default': item['id'] == default.pk, 'scoped': RoleScopePolicy.objects.filter(role_id=item['id']).exists(), 'applications': [
        {'projectId': scope.project_id, 'allForms': scope.all_forms, 'groups': scope.groups, 'tables': scope.tables}
        for scope in RoleApplicationAccess.objects.filter(role_id=item['id'])]}
        for item in AccessRole.objects.values('id', 'name', 'permissions', 'builtin')]
