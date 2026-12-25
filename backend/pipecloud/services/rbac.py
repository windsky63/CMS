from django.core.exceptions import PermissionDenied
from pipecloud.models import UserProjectRole

from platform_core.permissions import BASE_PERMISSIONS
PERMISSIONS = dict(BASE_PERMISSIONS)
from platform_core.registry import installed
for _plugin in installed():
    for _code, _description in _plugin.permissions.items():
        if _code in PERMISSIONS: raise RuntimeError(f"Duplicate core permission: {_code}")
        PERMISSIONS[_code] = _description



def permissions_by_project(user, project=None):
    """Return application behavior codes from legacy memberships and explicit role grants."""
    result = {}
    if user and user.is_authenticated and user.is_active:
        memberships = UserProjectRole.objects.filter(user=user)
        if project is not None:
            memberships = memberships.filter(project=project)
        memberships = list(memberships.values_list('project_id', 'role_id', 'role__permissions'))
        role_ids = {role_id for _, role_id, _ in memberships}
        from platform_core.models import RoleScopePolicy, RoleApplicationAccess
        restricted = set(RoleScopePolicy.objects.filter(role_id__in=role_ids).values_list('role_id', flat=True))
        allowed_scopes = RoleApplicationAccess.objects.filter(role_id__in=role_ids)
        if project is not None: allowed_scopes = allowed_scopes.filter(project=project)
        allowed = set(allowed_scopes.values_list('role_id', 'project_id'))
        for project_id, role_id, codes in memberships:
            if role_id in restricted and (role_id, project_id) not in allowed: continue
            result.setdefault(project_id, set()).update(code for code in codes if code in PERMISSIONS)
        scopes = RoleApplicationAccess.objects.filter(role__account_members__user=user)
        if project is not None: scopes = scopes.filter(project=project)
        for scope in scopes.select_related('role'):
            result.setdefault(scope.project_id, set()).update(code for code in scope.role.permissions if code in PERMISSIONS)
        all_roles = RoleScopePolicy.objects.filter(all_applications=True,role__account_members__user=user).select_related('role')
        for policy in all_roles:
            from pipecloud.models import Project
            ids = [getattr(project, 'pk', project)] if project is not None else Project.objects.values_list('pk',flat=True)
            for pk in ids: result.setdefault(pk,set()).update(code for code in policy.role.permissions if code in PERMISSIONS)
    return result


def permissions_for(user, project):
    if not user or not user.is_authenticated or not user.is_active: return set()
    if user.is_superuser: return set(PERMISSIONS)
    if project is None: return set()
    return permissions_by_project(user, project).get(getattr(project, 'pk', project), set())


def require_permission(user, project, code):
    if code not in permissions_for(user, project): raise PermissionDenied(f'没有“{PERMISSIONS.get(code, ("", code))[1]}”权限')


def form_permission(action, method):
    if method == 'GET': return 'form.view'
    if action in ('tables', 'table_detail'): return 'form.delete' if method == 'DELETE' else 'form.design'
    return {'POST':'form.record.create', 'PATCH':'form.record.edit', 'DELETE':'form.record.delete'}.get(method, 'form.view')


def endpoint_permission(suffix, action, method):
    if action == 'deletion_preview' or action == 'space' and method == 'DELETE': return 'project.delete'
    from platform_core.registry import endpoint_permission as plugin_permission
    registered = plugin_permission(suffix, method)
    if registered: return registered
    if suffix.endswith('/application/') or suffix.endswith('/presentation/'):
        return 'form.view' if method == 'GET' else 'form.design'
    if suffix.startswith('business-tables/'): return form_permission(action, method)
    if 'data-dashboard/' in suffix: return 'dashboard.view' if method in ('GET','HEAD','OPTIONS') else 'dashboard.edit'
    return 'project.view' if method in ('GET','HEAD','OPTIONS') else 'project.edit'
