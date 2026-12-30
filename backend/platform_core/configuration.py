from platform_core.role_access import permission_read
from copy import deepcopy
import json
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.module_loading import import_string
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from .models import PluginConfiguration, ConfigurationAudit
from .registry import installed, discover


def plugin_for(key, enabled=True):
    plugins = {p.id:p for p in installed()} if enabled else discover()
    if key not in plugins: raise ValidationError('插件不存在或未启用')
    return plugins[key]


def checked(plugin, values):
    if not isinstance(values, dict): raise ValidationError('插件配置必须是对象')
    try:
        if len(json.dumps(values, allow_nan=False)) > 65536: raise ValidationError('插件配置超过大小限制')
        result = import_string(plugin.config_validator)(deepcopy(values)) if plugin.config_validator else deepcopy(values)
        if not isinstance(result, dict): raise ValidationError('配置校验器必须返回对象')
        if len(json.dumps(result, allow_nan=False)) > 65536: raise ValidationError('插件配置超过大小限制')
        return result
    except (ValueError, TypeError) as exc: raise ValidationError('插件配置校验失败') from exc


def read(project, actor, plugin_id):
    require_permission(actor, project, 'project.view')
    plugin = plugin_for(plugin_id)
    config = PluginConfiguration.objects.filter(project=project, plugin_id=plugin_id).first()
    return {'values':config.values if config else deepcopy(plugin.config_defaults), 'version':config.version if config else plugin.config_version,
            'revision':config.revision if config else 0, 'upgrade_required':bool(config and config.version != plugin.config_version)}


@transaction.atomic
def save(project, actor, plugin_id, body):
    with permission_read():
        require_permission(actor, project, 'project.edit')
        require_permission(actor, project, 'project.view')
    plugin = plugin_for(plugin_id)
    Project.objects.select_for_update().get(pk=project.pk)
    config = PluginConfiguration.objects.filter(project=project, plugin_id=plugin_id).first()
    if body.get('revision') != (config.revision if config else 0): raise ValidationError('配置已更新，请刷新')
    if body.get('version') != plugin.config_version or config and config.version != plugin.config_version: raise ValidationError('配置版本不匹配，请先升级')
    values = checked(plugin, body.get('values'))
    before = {'values':config.values,'version':config.version,'revision':config.revision} if config else {}
    if config: config.values = values; config.revision += 1; config.save()
    else: config = PluginConfiguration.objects.create(project=project,plugin_id=plugin_id,version=plugin.config_version,values=values)
    ConfigurationAudit.objects.create(configuration=config, actor=actor, previous=before, current={'values':config.values,'version':config.version,'revision':config.revision})
    return config


@transaction.atomic
def upgrade(project, actor, plugin_id, execute=False):
    require_permission(actor, project, 'project.edit')
    plugin = plugin_for(plugin_id, enabled=False)
    Project.objects.select_for_update().get(pk=project.pk)
    config = PluginConfiguration.objects.get(project=project,plugin_id=plugin_id)
    if config.version > plugin.config_version: raise ValidationError('禁止隐式降级插件配置')
    before = {'values':deepcopy(config.values),'version':config.version,'revision':config.revision}
    values, version = deepcopy(config.values), config.version
    while version < plugin.config_version:
        hook = plugin.config_upgrades.get(str(version))
        if not hook: raise ValidationError(f'缺少从配置版本 {version} 升级的转换函数')
        values = import_string(hook)(deepcopy(values)); version += 1
    values = checked(plugin, values)
    if execute and config.version != version:
        config.values, config.version = values, version; config.revision += 1; config.save()
        ConfigurationAudit.objects.create(configuration=config,actor=actor,previous=before,current={'values':values,'version':version,'revision':config.revision})
    if not execute: transaction.set_rollback(True)
    return {'values':values,'version':version,'written':execute and before['version']!=version}
