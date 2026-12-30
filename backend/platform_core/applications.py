"""Idempotent provisioning and routing for applications declared by installed plugins."""
import logging
from datetime import date
from hashlib import sha256

from django.db import IntegrityError, transaction, connection
from django.db.models import Q, Max
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils.module_loading import import_string
from pipecloud.models import Project
from .models import PluginApplication, ApplicationInstance, ApplicationPlugin
from .registry import discover, installed, validate, validation_plugins, validation_registry


def ensure_applications(plugin_ids=None):
    plugins = installed() if plugin_ids is None else validate([discover()[key] for key in plugin_ids])
    for plugin in plugins:
        if plugin.application_extension:
            # Upgrades may require a data-conversion preview. Catalog reads and
            # global installation never implicitly modify a host application's forms.
            continue
        if not plugin.default_application:
            continue
        from .models import ApplicationDeletion
        if not plugin.singleton_application and ApplicationDeletion.objects.filter(default_plugins__contains=[plugin.id]).exists():
            continue
        if not PluginApplication.objects.filter(plugin_id=plugin.id).exists():
            try:
                with transaction.atomic():
                    position = (Project.objects.aggregate(value=Max('sort_order'))['value'] or 0) + 1
                    project = Project.objects.create(project_name=plugin.default_application['name'], sort_order=position)
                    PluginApplication.objects.create(plugin_id=plugin.id, project=project)
            except IntegrityError:
                if not PluginApplication.objects.filter(plugin_id=plugin.id).exists():
                    raise
        application = PluginApplication.objects.select_related('project').get(plugin_id=plugin.id)
        if (plugin.application_initializer or plugin.data_pack) and application.initialized_version < plugin.application_init_version:
            with validation_plugins(plugins):
                initialize_application(plugin, application)
        for instance in ApplicationInstance.objects.filter(plugin_id=plugin.id, initialized_version__lt=plugin.application_init_version).select_related('project'):
            with validation_plugins(plugins):
                initialize_application(plugin, instance)


def initialize_application(plugin, application):
    """Session lock survives MySQL DDL commits; failed initialization remains retryable."""
    database = sha256(str(connection.settings_dict['NAME']).encode()).hexdigest()[:8]
    lock = f'erp_app_init_{database}_{plugin.id}_{application.project_id}'
    with connection.cursor() as cursor:
        cursor.execute('SELECT GET_LOCK(%s, 60)', [lock])
        if cursor.fetchone()[0] != 1:
            raise ValidationError('插件表单正在初始化，请稍后刷新')
    try:
        application.refresh_from_db()
        if application.initialized_version >= plugin.application_init_version:
            return
        try:
            from .record_context import mutation
            if application.plugin_id != plugin.id:
                raise ValidationError('应用与初始化插件不匹配')
            # First installation may run before this plugin is in the live registry.
            registry = validation_registry()
            if not any(item.id == plugin.id for item in registry):
                registry = (*registry, plugin)
            with validation_plugins(registry), mutation(None, application.project, source='plugin_initialization'):
                if plugin.data_pack:
                    from .data_packs import initialize
                    initialize(plugin,application.project)
                if plugin.application_initializer:import_string(plugin.application_initializer)(application.project)
        except Exception as exc:
            logging.getLogger(__name__).exception('Plugin application initialization failed: %s', plugin.id)
            if isinstance(application, ApplicationPlugin):
                application.last_error = '初始化未完成，已保留进度，请重试；详细原因见服务日志。'
                application.save(update_fields=['last_error'])
            raise ValidationError(f'{plugin.id} 标准表单初始化失败，已保留进度，请重试或查看服务日志') from exc
        application.initialized_version = plugin.application_init_version
        fields = ['initialized_version']
        if isinstance(application, ApplicationPlugin):
            application.last_error = ''
            application.revision += 1
            fields += ['last_error', 'revision']
        application.save(update_fields=fields)
    finally:
        with connection.cursor() as cursor:
            cursor.execute('SELECT RELEASE_LOCK(%s)', [lock])


def application_types():
    return [{'id': plugin.id, 'name': plugin.default_application['name']}
            for plugin in installed() if plugin.default_application and not plugin.singleton_application]


def application_plugin(project):
    default = getattr(project, 'plugin_application', None)
    instance = getattr(project, 'application_instance', None)
    if default and instance:
        raise PermissionDenied('应用存在冲突的插件归属')
    registration = default or instance
    if not registration:
        return None
    known = discover().get(registration.plugin_id)
    if known and known.application_extension:
        return None  # Historical application-type metadata no longer owns this application.
    plugin = next((p for p in validation_registry() if p.id == registration.plugin_id and p.default_application), None)
    if not plugin:
        raise PermissionDenied('应用插件已停用')
    return plugin


def require_application(project, actor, plugin_id):
    """Check application capability activation, including service calls outside HTTP."""
    from pipecloud.services.rbac import permissions_for
    plugin = next((p for p in validation_registry() if p.id == plugin_id), None)
    if not plugin:
        raise PermissionDenied('应用功能插件已停用')
    if plugin.application_extension:
        if not ApplicationPlugin.objects.filter(project=project, plugin_id=plugin_id,
                initialized_version__gt=0).exists():
            raise PermissionDenied('当前应用尚未启用此功能，或初始化尚未完成')
    else:
        owner = application_plugin(project)
        if not owner or owner.id != plugin_id:
            raise PermissionDenied('当前应用未启用此功能')
    if not {'project.view', *plugin.application_permissions} <= permissions_for(actor, project):
        raise PermissionDenied('没有此应用的业务访问权限')


def describe_application(project, permissions):
    result = {'id': project.pk, 'project_name': project.project_name, 'name': project.project_name, 'icon': project.icon, 'icon_background': project.icon_background,
              'start_date': project.start_date.isoformat() if project.start_date and 'project.view' in permissions else None,
              'permissions': sorted(permissions)}
    from .application_features import application_plugins
    features = application_plugins(project, permissions)
    result['enabled_plugins'] = [item['id'] for item in features if item['enabled']]
    result['plugin_entries'] = {item['id']: item['entry_path'] for item in features if item['entry_path']}
    plugin = application_plugin(project)
    result['can_delete'] = not bool(plugin and plugin.singleton_application)
    if plugin:
        result['plugin_id'] = plugin.id
        if {'project.view', *plugin.application_permissions} <= permissions:
            result['entry_path'] = f'{plugin.default_application["entry"]}?project_id={project.pk}'
    return result


def application_catalog(actor):
    from pipecloud.services.rbac import permissions_by_project, PERMISSIONS
    rows = visible_applications(Project.objects.select_related('plugin_application', 'application_instance').prefetch_related('enabled_plugins'))
    if actor.is_superuser:
        return [describe_application(row, PERMISSIONS.keys()) for row in rows]
    from .role_access import allowed_codes, grants_by_project
    snapshot = grants_by_project(actor)
    grants = permissions_by_project(actor, snapshot=snapshot)
    grants = {project_id: codes for project_id, codes in grants.items() if 'project.view' in codes}
    result = []
    for row in rows.filter(pk__in=grants):
        codes = grants[row.pk].copy()
        if 'project.delete' not in allowed_codes(actor, row, {'project.delete'}, whole=True, snapshot=snapshot.get(row.pk, [])):
            codes.discard('project.delete')
        result.append(describe_application(row, codes))
    return result


@transaction.atomic
def reorder_applications(actor, order, previous_order):
    from .preset_roles import global_allows
    if not actor.is_authenticated or not actor.is_active or not global_allows(actor, 'applications.manage'):
        raise PermissionDenied('需要管理员权限调整应用顺序')
    if any(not isinstance(value, list) or any(type(item) is not int or item <= 0 for item in value)
           or len(value) != len(set(value)) for value in (order, previous_order)):
        raise ValidationError('应用排序列表无效或包含重复编号')
    # Lock in primary-key order so concurrent reorder requests serialize safely.
    locked = list(Project.objects.select_for_update().order_by('pk'))
    visible = list(visible_applications(Project.objects.all()).values_list('pk', flat=True))
    if previous_order != visible:
        raise ValidationError('应用列表或顺序已变化，请刷新后重新调整', code='conflict')
    if set(order) != set(visible):
        raise ValidationError('排序必须包含当前完整应用列表')
    visible_ids = set(visible)
    replacements = iter(order)
    current = sorted(locked, key=lambda item: (item.sort_order, item.pk))
    complete = [next(replacements) if item.pk in visible_ids else item.pk for item in current]
    positions = {identity: position for position, identity in enumerate(complete, 1)}
    for item in locked:
        item.sort_order = positions[item.pk]
    Project.objects.bulk_update(locked, ['sort_order'])
    from .events import publish
    publish('application.order_changed', actor_id=actor.pk, previous_order=previous_order, order=order)
    return application_catalog(actor)


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 255:
        raise ValidationError('名称须为1至255个字符')
    return value.strip()


def _start_date(value):
    if value is None or value == '':
        return None
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except (TypeError, ValueError):
        pass
    raise ValidationError('开始日期须为有效的 YYYY-MM-DD 日期')


def _icon(value):
    if value not in ['folder', 'document', 'users', 'box', 'money', 'chart', 'calendar', 'building', 'flow', 'shield', 'cart', 'clipboard', 'truck', 'tools', 'purchase', 'inventory', 'finance', 'personnel', 'logistics', 'report', 'project', 'organization', 'approval', 'safety', 'schedule', 'maintenance', 'check', 'settings']:
        raise ValidationError('应用图标无效')
    return value


def _icon_background(value):
    if not isinstance(value, str):
        raise ValidationError('请选择有效的 RGB 颜色')
    return Project._meta.get_field('icon_background').clean(value, None).upper()


def create_application(actor, name, plugin_id=None, *, start_date=None, icon='document', icon_background=''):
    from .preset_roles import global_allows
    if not actor.is_authenticated or not actor.is_active or not global_allows(actor, 'applications.manage'):
        raise PermissionDenied('需要管理员权限')
    plugin = None
    if plugin_id is not None:
        plugin = next((item for item in installed() if item.id == plugin_id and (item.default_application or item.application_extension)), None)
        if plugin and plugin.singleton_application:
            raise ValidationError('此插件使用自带的默认应用，不支持创建其他应用')
        if not plugin:
            raise ValidationError('应用插件不存在或未启用')
    with transaction.atomic():
        position = (Project.objects.aggregate(value=Max('sort_order'))['value'] or 0) + 1
        project = Project.objects.create(project_name=_name(name), start_date=_start_date(start_date), icon=_icon(icon), icon_background=_icon_background(icon_background), sort_order=position)
        if plugin and not plugin.application_extension:
            instance = ApplicationInstance.objects.create(project=project, plugin_id=plugin.id)
    # MySQL DDL must run after the project transaction commits. Failed provisioning
    # keeps the application and its initialization marker for a retry.
    if plugin:
        if plugin.application_extension:
            from .application_features import enable_application_plugin
            enable_application_plugin(project, actor, plugin.id)
        else:
            initialize_application(plugin, instance)
    return project


@transaction.atomic
def update_application(actor, project_id, changes):
    from pipecloud.services.rbac import require_permission
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied('请先登录')
    project = Project.objects.select_for_update().get(pk=project_id)
    plugin = application_plugin(project)
    from .role_access import permission_read
    with permission_read():
        require_permission(actor, project, 'project.view')
        require_permission(actor, project, 'project.edit')
    if not changes or set(changes) - {'name', 'start_date', 'icon', 'icon_background'}:
        raise ValidationError('只能更新应用名称、开始日期、图标和图标底色')
    if 'name' in changes:
        project.project_name = _name(changes['name'])
    if 'icon' in changes:
        project.icon = _icon(changes['icon'])
    if 'icon_background' in changes:
        project.icon_background = _icon_background(changes['icon_background'])
    if 'start_date' in changes:
        project.start_date = _start_date(changes['start_date'])
    project.save(update_fields=['project_name', 'start_date', 'icon', 'icon_background', 'updated_at'])
    return project


def visible_applications(queryset):
    singleton_ids = [p.id for p in discover().values() if p.singleton_application]
    active = [p.id for p in validation_registry() if p.default_application]
    # An extension being disabled must never hide its host application's manual forms.
    active += [p.id for p in discover().values() if p.application_extension]
    return queryset.filter(
        Q(plugin_application__isnull=True) | Q(plugin_application__plugin_id__in=active),
        Q(application_instance__isnull=True) | Q(application_instance__plugin_id__in=active),
    ).exclude(plugin_application__isnull=False, application_instance__isnull=False).exclude(application_instance__plugin_id__in=singleton_ids)
