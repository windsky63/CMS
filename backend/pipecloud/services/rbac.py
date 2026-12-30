from django.core.exceptions import PermissionDenied
from platform_core.permissions import BASE_PERMISSIONS
PERMISSIONS = dict(BASE_PERMISSIONS)
from platform_core.registry import installed
for _plugin in installed():
    for _code, _description in _plugin.permissions.items():
        if _code in PERMISSIONS: raise RuntimeError(f"Duplicate core permission: {_code}")
        PERMISSIONS[_code] = _description



def permissions_by_project(user, project=None, *, snapshot=None):
    """Return application behavior codes from legacy memberships and explicit role grants."""
    result = {}
    if user and user.is_authenticated and user.is_active:
        from platform_core.role_access import grants_by_project
        current = grants_by_project(user, None if project is None else [project]) if snapshot is None else snapshot
        for project_id, grants in current.items():
            if project is not None and project_id != getattr(project, 'pk', project): continue
            for role, _ in grants:
                result.setdefault(project_id, set()).update(code for code in role.permissions if code in PERMISSIONS)
    return result


def permissions_for(user, project):
    if not user or not user.is_authenticated or not user.is_active: return set()
    if user.is_superuser: return set(PERMISSIONS)
    if project is None: return set()
    from platform_core.role_access import grants
    return {code for role, _ in grants(user, project) for code in role.permissions if code in PERMISSIONS}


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
