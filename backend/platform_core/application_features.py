"""Application-scoped plugin activation; applications themselves have no plugin type."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods

from pipecloud.models import Project
from pipecloud.services.rbac import permissions_for, require_permission
from .models import ApplicationPlugin
from .registry import installed, validation_registry


def extension_for(plugin_id):
    plugin = next((item for item in validation_registry() if item.id == plugin_id and item.application_extension), None)
    if not plugin:
        raise ValidationError('应用功能不存在或插件尚未启用')
    return plugin


def can_enable(plugin, permissions):
    return {'project.view', 'project.edit', 'form.design', plugin.application_extension['permission']} <= set(permissions)


def application_plugins(project, permissions):
    registrations = {item.plugin_id: item for item in project.enabled_plugins.all()}
    result = []
    for plugin in installed():
        if not plugin.application_extension:
            continue
        registration = registrations.get(plugin.id)
        ready = bool(registration and registration.initialized_version > 0)
        accessible = {'project.view', *plugin.application_permissions} <= set(permissions)
        result.append({'id': plugin.id, 'name': plugin.application_extension['name'], 'enabled': ready,
                       'update_available': bool(ready and registration.initialized_version < plugin.application_init_version),
                       'configured': registration is not None, 'can_enable': can_enable(plugin, permissions),
                       'initialized_version': registration.initialized_version if registration else 0,
                       'last_error': registration.last_error if registration and can_enable(plugin, permissions) else '',
                       'entry_path': f'{plugin.application_extension["entry"]}?project_id={project.pk}' if ready and accessible else None})
    return result


def enable_application_plugin(project, actor, plugin_id):
    from .applications import initialize_application
    plugin = extension_for(plugin_id)
    from .role_access import require
    from .role_access import permission_read
    with permission_read():
        require(actor, project, 'form.design', whole=True)
        for code in ('project.view', 'project.edit', 'form.design', plugin.application_extension['permission']):
            require_permission(actor, project, code)
    registration, _ = ApplicationPlugin.objects.get_or_create(project=project, plugin_id=plugin.id)
    initialize_application(plugin, registration)
    return registration


@require_http_methods(['GET', 'POST'])
def features(request, project_id, plugin_id=None):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({'error': '请先登录'}, status=401)
    try:
        from .context import request_project
        from .applications import describe_application
        project = request_project(request, route_id=project_id)
        require_permission(request.user, project, 'project.view')
        if plugin_id is None and request.method == 'GET':
            return JsonResponse({'features': application_plugins(project, permissions_for(request.user, project))})
        if plugin_id is not None and request.method == 'POST':
            enable_application_plugin(project, request.user, plugin_id)
            return JsonResponse(describe_application(project, permissions_for(request.user, project)))
        return JsonResponse({'error': '请求方法不支持此操作'}, status=405)
    except PermissionDenied as exc:
        return JsonResponse({'error': str(exc)}, status=403)
    except Project.DoesNotExist:
        return JsonResponse({'error': '应用不存在'}, status=404)
    except ValidationError as exc:
        return JsonResponse({'error': '；'.join(exc.messages)}, status=400)
