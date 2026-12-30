"""Shared request context for plugin API implementations."""
from platform_core.role_access import permission_read
from dataclasses import dataclass
from django.core.exceptions import PermissionDenied, ValidationError
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission


def request_project(request, *, route_id=None, required=True):
    """Resolve the access scope once. A request body may describe a different share target."""
    ids = request.GET.getlist('project_id')
    if len(ids) > 1 or (route_id is not None and ids and ids != [str(route_id)]):
        raise ValidationError('请求的应用范围不一致')
    if route_id is None and not ids:
        if required:
            raise ValidationError('请指定唯一的应用')
        return None
    raw = str(route_id) if route_id is not None else ids[0]
    if not raw.isascii() or not raw.isdecimal() or len(raw) > 19 or not 0 < int(raw) < 2**63:
        raise ValidationError('应用编号无效')
    project = getattr(request, '_erp_project', None)
    if project is None or project.pk != int(raw):
        from .applications import application_plugin
        try:
            project = Project.objects.select_related('plugin_application', 'application_instance').get(pk=int(raw))
        except Project.DoesNotExist as exc:
            raise ValidationError('应用不存在') from exc
        application_plugin(project)
        request._erp_project = project
    return project


@dataclass(frozen=True)
class Context:
    user: object
    project: Project

    @classmethod
    @permission_read()
    def from_request(cls, request, permission, *, plugin_id=None):
        if not request.user.is_authenticated or not request.user.is_active: raise PermissionDenied('请先登录')
        project = request_project(request)
        if plugin_id:
            from .applications import require_application
            require_application(project, request.user, plugin_id)
        if permission is not None: require_permission(request.user, project, permission)
        return cls(request.user, project)
