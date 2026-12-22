"""Authorization shared by HTTP views and model tools."""
from django.conf import settings
from django.core.exceptions import PermissionDenied

from pipecloud.models import ProjectDashboardMember


def dashboard_permissions(project, user=None):
    mode = getattr(settings, 'PIPECLOUD_DASHBOARD_ACCESS_MODE', 'members')
    from pipecloud.services.rbac import permissions_for
    codes = permissions_for(user, project)
    return {'canView': 'dashboard.view' in codes, 'canEdit': 'dashboard.edit' in codes, 'canManagePages':'dashboard.pages' in codes, 'canRestore':'dashboard.restore' in codes, 'canRecordCompletion':'completion.record' in codes, 'mode': mode}


def require_dashboard_access(project, user=None, *, edit=False):
    permissions = dashboard_permissions(project, user)
    if not permissions['canEdit' if edit else 'canView']:
        raise PermissionDenied('没有该项目看板的编辑权限' if edit else '请登录并联系管理员授予该项目看板访问权限')
    return permissions


def actor_name(user=None):
    return user.get_username() if user is not None and user.is_authenticated else '本地单机用户'
