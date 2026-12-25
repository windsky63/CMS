"""Read-only deployment preflight and auditable, restart-based activation plans."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json
import os
from django.conf import settings
from django.core.exceptions import ValidationError, ImproperlyConfigured
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone
from .registry import discover, validate, configured_ids


def fingerprint():
    data = [asdict(p) for _, p in sorted(discover().items())]
    return sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def route_conflicts(plugins):
    from django.urls import get_resolver, URLResolver
    seen = set()
    def walk(patterns, prefix=''):
        for pattern in patterns:
            path = prefix + str(pattern.pattern)
            if isinstance(pattern, URLResolver): walk(pattern.url_patterns, path)
            elif path in seen: raise ValidationError(f'Duplicate plugin route: {path}')
            else: seen.add(path)
    from pipecloud.urls import CORE_URLPATTERNS
    walk(CORE_URLPATTERNS)
    for plugin in plugins:
        if plugin.urls: walk(get_resolver(plugin.urls).url_patterns)


def preflight(enabled, require_build=True):
    discovered = discover()
    if not isinstance(enabled, list) or any(not isinstance(key, str) for key in enabled) or len(set(enabled)) != len(enabled):
        raise ValidationError('插件列表格式无效或重复')
    unknown = set(enabled) - discovered.keys()
    if unknown: raise ValidationError(f'未知插件：{sorted(unknown)}')
    try: plugins = validate([discovered[key] for key in enabled])
    except ImproperlyConfigured as exc: raise ValidationError(str(exc)) from exc
    route_conflicts(plugins)
    from django.utils.module_loading import import_string
    for plugin in plugins:
        if plugin.data_pack:
            from .data_packs import load
            load(plugin)
        hooks = [plugin.config_validator, plugin.application_initializer, plugin.private_forms, *plugin.record_hooks, *plugin.config_upgrades.values(), *(control.get('validator','') for control in plugin.field_controls.values()), *(spec[key] for spec in plugin.job_handlers.values() for key in ('handler','authorize'))]
        hooks += [spec[key] for spec in plugin.ai_tools.values() for key in ('authorize','handler','prepare') if key in spec]
        hooks += list(plugin.dashboard_panels.values())
        for hook in hooks:
            if not hook: continue
            try:
                if not callable(import_string(hook)): raise ImportError('not callable')
            except (ImportError, AttributeError) as exc: raise ValidationError(f'插件转换/校验函数不可用：{hook}') from exc
    executor = MigrationExecutor(connection)
    if executor.migration_plan(executor.loader.graph.leaf_nodes()): raise ValidationError('存在未执行的数据库迁移，请先迁移再预检')
    removed = set(discovered) - set(enabled)
    if removed:
        from pipecloud.models import BusinessTable
        from .models import PluginApplication, ApplicationInstance, ApplicationPlugin, FormShare
        owners = {}
        for model in (PluginApplication, ApplicationInstance, ApplicationPlugin):
            for project_id, plugin_id in model.objects.values_list('project_id', 'plugin_id'):
                owners.setdefault(project_id, set()).add(plugin_id)
        for table in BusinessTable.objects.only('id', 'project_id', 'fields').iterator(chunk_size=500):
            providers = {field.get('control', '').split('.')[0] for field in table.fields} & removed
            if providers and (not providers <= owners.get(table.project_id, set()) or FormShare.objects.filter(table=table, mode__in=['read', 'write']).exists()):
                raise ValidationError('仍有其他应用表单或共享表单使用待停用插件的字段控件，请先完成表单升级或解除共享')
    if 'approval' in removed:
        from pipecloud.models import WorkflowInstance
        if WorkflowInstance.objects.filter(status='running').exists(): raise ValidationError('仍有进行中的审批，不能停用审批插件')
    from .models import Delivery
    from .events import _handlers
    for event_name, subscriber in Delivery.objects.exclude(status='done').values_list('event__name','subscriber').distinct():
        if subscriber.split('.')[0] in enabled and subscriber not in _handlers.get(event_name, {}):
            raise ValidationError(f'未完成事件的订阅接口已移除：{subscriber}，请保留兼容处理器或先完成事件迁移')
    from .models import PluginConfiguration
    for plugin in plugins:
        if PluginConfiguration.objects.filter(plugin_id=plugin.id).exclude(version=plugin.config_version).exists():
            raise ValidationError(f'{plugin.id} 存在未升级或不兼容的配置，请先执行配置升级预览')
    for plugin_id in removed:
        if Delivery.objects.filter(subscriber__startswith=f'{plugin_id}.').exclude(status='done').exists():
            raise ValidationError(f'{plugin_id} 存在未完成事件投递，不能停用')
    if require_build:
        artifact = Path(getattr(settings, 'ERP_FRONTEND_PLUGIN_ARTIFACT', settings.BASE_DIR.parent / 'frontend/dist/plugin-contracts.json'))
        try: frontend = json.loads(artifact.read_text(encoding='utf-8'))
        except (OSError, ValueError) as exc: raise ValidationError('未找到有效前端构建清单，请先运行 npm run build') from exc
        if frontend.get('apiVersion') != 1: raise ValidationError('前端平台接口版本不匹配')
        records = frontend.get('plugins')
        if not isinstance(records, list): raise ValidationError('前端构建清单格式无效')
        entries = {p.get('id'): p for p in records if isinstance(p, dict)}
        if len(entries) != len(records): raise ValidationError('前端插件清单重复或格式无效')
        for plugin in plugins:
            entry = entries.get(plugin.id)
            if not entry or entry.get('version') != plugin.version or entry.get('apiVersion') != plugin.api_version:
                raise ValidationError(f'前后端插件不匹配：{plugin.id}')
            if sorted(entry.get('requires', [])) != sorted(plugin.requires): raise ValidationError(f'前后端依赖不匹配：{plugin.id}')
            expected = sorted((key, value['base_type']) for key, value in plugin.field_controls.items())
            actual = sorted((value['id'], value['baseType']) for value in entry.get('fieldControls', []))
            if actual != expected: raise ValidationError(f'前后端字段控件不匹配：{plugin.id}')
    return {'enabled': [p.id for p in plugins], 'fingerprint': fingerprint(), 'restart_required': True, 'build_checked': require_build}


def propose(enabled, actor):
    from .models import PluginPlan
    report = preflight(enabled)
    return PluginPlan.objects.create(enabled=report['enabled'], base_enabled=list(configured_ids()), actor=actor, fingerprint=report['fingerprint'])


def apply(plan_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT GET_LOCK('erp_plugin_activation', 0)")
        if cursor.fetchone()[0] != 1: raise ValidationError('另一个部署正在应用插件配置，请稍后重试')
    try: return _apply(plan_id)
    finally:
        with connection.cursor() as cursor: cursor.execute("SELECT RELEASE_LOCK('erp_plugin_activation')")


def _apply(plan_id):
    from .models import PluginPlan
    if getattr(settings, 'ERP_ENABLED_PLUGINS', None) is not None:
        raise ValidationError('部署已固定 ERP_ENABLED_PLUGINS，须先移除固定配置才能应用计划')
    with transaction.atomic():
        plan = PluginPlan.objects.select_for_update().get(pk=plan_id)
        target = Path(getattr(settings, 'ERP_PLUGIN_STATE_FILE', settings.BASE_DIR / '.plugin-state.json'))
        own_state = False
        if target.exists():
            try: own_state = json.loads(target.read_text(encoding='utf-8')).get('plan_id') == plan.pk
            except ValueError: raise ValidationError('当前部署状态文件损坏')
        if plan.status == 'applied' and not own_state: raise ValidationError('计划已被后续部署替代，回退须重新生成计划')
        if not own_state and set(plan.base_enabled) != set(configured_ids()): raise ValidationError('启用配置已变化，请重新生成计划')
        if plan.fingerprint != fingerprint(): raise ValidationError('代码清单已变化，请重新创建计划')
        report = preflight(plan.enabled)
        if plan.status not in ('proposed', 'applying', 'applied'): raise ValidationError('计划状态无效')
        plan.status = 'applying'; plan.save(update_fields=['status'])
    # Dynamic form DDL must run after the plan transaction commits, before activation.
    from .applications import ensure_applications
    ensure_applications(plan.enabled)
    # A crash can leave 'applying'; running the same command safely repairs it.
    target = Path(getattr(settings, 'ERP_PLUGIN_STATE_FILE', settings.BASE_DIR / '.plugin-state.json'))
    temporary = target.with_suffix('.tmp')
    target.parent.mkdir(parents=True, exist_ok=True)
    data = {**report, 'plan_id': plan.pk}
    with temporary.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.flush(); os.fsync(stream.fileno())
    os.replace(temporary, target)
    PluginPlan.objects.filter(pk=plan.pk).update(status='applied', applied_at=timezone.now())
    return data
