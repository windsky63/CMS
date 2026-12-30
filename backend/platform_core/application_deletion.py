"""Explicit permanent deletion, with a durable journal for post-commit MySQL DDL."""
from platform_core.role_access import permission_read
import hashlib
import json
import logging
import re
from django.apps import apps
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import connection, transaction, models
from django.utils import timezone
from pipecloud.models import BusinessTable, BusinessTableRow, Project
from .models import ApplicationDeletion, FileVersion, Job, StoredFile, FormShare, JobSchedule, PluginApplication
from .role_access import require

SALT = 'erp.application.permanent-delete.v1'


def graph(project):
    """Follow dependent ownership, including PROTECT, without following nullable references."""
    result = {Project: {project.pk}}
    from .models import Event
    from django.db.models import Q
    event_ids = set(Event.objects.filter(Q(payload__project_id=project.pk) | Q(payload__snapshot__project_id=project.pk)).values_list('pk', flat=True))
    if event_ids: result[Event] = event_ids
    relations = [(model, field) for model in apps.get_models(include_auto_created=True)
        for field in model._meta.local_fields if field.is_relation and (field.many_to_one or field.one_to_one)]
    changed = True
    while changed:
        changed = False
        for model, field in relations:
            parent = field.remote_field.model
            if parent not in result or field.remote_field.on_delete in (models.SET_NULL, models.SET_DEFAULT, models.DO_NOTHING): continue
            ids = set(model._base_manager.filter(**{f'{field.attname}__in': result[parent]}).values_list('pk', flat=True))
            new = ids - result.get(model, set())
            if new:
                result.setdefault(model, set()).update(new)
                changed = True
    return result, relations


def inspect(project, owned):
    blockers = []
    tables = list(BusinessTable.objects.filter(project=project))
    ids = {table.pk for table in tables}
    for table in BusinessTable.objects.exclude(project=project):
        if any((field.get('reference') or {}).get('table') in {f'custom:{pk}' for pk in ids}
               or (field.get('lookup') or {}).get('table') in ids for field in table.fields):
            blockers.append(f'其他应用的表单“{table.name}”仍引用本应用表单，请先解除引用')
    for model, pks in owned.items():
        if model is FormShare: continue  # Revoking a share must preserve its consuming application.
        names = {field.name for field in model._meta.fields}
        query = model._base_manager.filter(pk__in=pks)
        if 'project' in names and query.exclude(project_id=project.pk).exists():
            blockers.append(f'{model._meta.label} 包含其他应用的数据，不能级联删除')
        for relation in ('table', 'row__table', 'source__table'):
            if relation.split('__')[0] not in names: continue
            if query.filter(**{f'{relation}__isnull': False}).exclude(**{f'{relation}__project_id': project.pk}).exists():
                blockers.append(f'{model._meta.label} 存在跨应用引用，请先解除引用')
    if Job.objects.filter(project=project, status='running').exists(): blockers.append('应用仍有运行中的任务，请先取消并等待任务结束')
    if any(table.schema_busy for table in tables): blockers.append('应用仍有表结构升级正在执行，请等待完成')
    digest = hashlib.sha256()
    resources = []
    for model, pks in sorted(owned.items(), key=lambda item: item[0]._meta.label):
        resources.append({'kind': model._meta.label, 'name': str(model._meta.verbose_name), 'count': len(pks)})
        digest.update(model._meta.label.encode())
        for row in model._base_manager.filter(pk__in=pks).order_by('pk').values().iterator():
            digest.update(json.dumps(row, sort_keys=True, default=str, ensure_ascii=False).encode())
    from pipecloud.models import WorkflowInstance, OperationLog
    from .models import RecordRevision, FileAudit, DirectoryAudit, FormConfigurationAudit
    histories = sum(model.objects.filter(project_id_value=project.pk).count() for model in
        (RecordRevision, FileAudit, DirectoryAudit, FormConfigurationAudit, OperationLog))
    impact = {'tables': len(tables), 'records': BusinessTableRow.all_objects.filter(table_id__in=ids).count(),
        'files': StoredFile.objects.filter(project=project).count(), 'jobs': Job.objects.filter(project=project).count(),
        'approvals': WorkflowInstance.objects.filter(row__table__project=project).count(),
        'schedules': JobSchedule.objects.filter(project=project).count(), 'histories': histories, 'resources': resources}
    digest.update(json.dumps(impact, sort_keys=True).encode())
    return impact, sorted(set(blockers)), digest.hexdigest()


def protect_default_application(project):
    from .applications import application_plugin
    plugin = application_plugin(project)
    if plugin and plugin.singleton_application:
        raise ValidationError('插件自带应用不能删除，请在插件管理中停用对应插件')


def preview(actor, project):
    protect_default_application(project)
    with permission_read():
        require(actor, project, 'project.delete', whole=True)
        require(actor, project, 'project.view')
    owned, _ = graph(project)
    impact, blockers, fingerprint = inspect(project, owned)
    return {'id': project.pk, 'name': project.project_name, 'impact': impact, 'blockers': blockers,
        'confirmation': signing.dumps({'actor': actor.pk, 'project': project.pk, 'fingerprint': fingerprint}, salt=SALT)}


def cleanup(deletion):
    """Idempotent; failures keep the durable cleanup list and never revive a deleted app."""
    try:
        if connection.in_atomic_block: raise RuntimeError('Physical cleanup must run after database commit')
        with connection.cursor() as cursor:
            for name in deletion.physical_tables:
                if not re.fullmatch(r'pipecloud_user_table_[1-9][0-9]*', name): raise ValueError('Invalid physical table name')
                cursor.execute(f'DROP TABLE IF EXISTS {connection.ops.quote_name(name)}')
        from .files import storage
        for key in deletion.storage_keys: storage().delete(key)
        deletion.status = 'completed'; deletion.error = ''; deletion.completed_at = timezone.now()
    except Exception:
        logging.getLogger(__name__).exception('Application physical cleanup pending: %s', deletion.pk)
        deletion.status = 'pending_cleanup'; deletion.error = '存储清理尚未完成，请运行 cleanup_application_deletions 重试'
    deletion.save(update_fields=['status', 'error', 'completed_at'])


def execute(actor, project, body):
    protect_default_application(project)
    with permission_read():
        require(actor, project, 'project.delete', whole=True)
        require(actor, project, 'project.view')
    try: confirmed = signing.loads(body.get('confirmation', ''), salt=SALT, max_age=600)
    except (signing.BadSignature, TypeError): raise ValidationError('删除确认已失效，请重新查看影响清单')
    if confirmed.get('actor') != actor.pk or confirmed.get('project') != project.pk or body.get('name') != project.project_name:
        raise ValidationError('请使用当前账号确认并输入完整应用名称')
    with transaction.atomic():
        project = Project.objects.select_for_update().get(pk=project.pk)
        owned, relations = graph(project)
        # A worker claims jobs without locking the project. Lock its queued/running jobs
        # before inspecting, so a queued task cannot start between validation and deletion.
        list(Job.objects.select_for_update().filter(project=project).values_list('pk', flat=True))
        impact, blockers, fingerprint = inspect(project, owned)
        if blockers: raise ValidationError(blockers)
        if confirmed.get('fingerprint') != fingerprint: raise ValidationError('应用数据或权限已变化，请重新查看影响清单后确认')
        deletion = ApplicationDeletion.objects.create(project_id_value=project.pk, project_name=project.project_name,
            actor=actor, impact=impact, default_plugins=list(PluginApplication.objects.filter(project=project).values_list('plugin_id', flat=True)),
            physical_tables=[f'pipecloud_user_table_{pk}' for pk in owned.get(BusinessTable, set())],
            storage_keys=list(FileVersion.objects.filter(file__project=project).values_list('storage_key', flat=True)))
        # Nullable references can be detached safely, including self-references and retry links.
        for model, field in relations:
            parent = field.remote_field.model
            if parent not in owned: continue
            if field.null:
                model._base_manager.filter(**{f'{field.attname}__in': owned[parent]}).update(**{field.attname: None})
        remaining = dict(owned)
        while remaining:
            leaves = [model for model in remaining if not any(child in remaining and field.remote_field.model is model
                and not field.null and field.remote_field.model in remaining for child, field in relations)]
            if not leaves: raise ValidationError('发现循环依赖，已停止删除并回滚数据')
            for model in leaves:
                # The complete, validated dependency graph replaces ORM cascade collection here.
                model._base_manager.filter(pk__in=remaining.pop(model))._raw_delete(using=connection.alias)
        # Histories store IDs instead of FKs; remove only this application's history.
        from .models import RecordRevision, FileAudit, DirectoryAudit, FormConfigurationAudit
        from pipecloud.models import OperationLog
        for model in (RecordRevision, FileAudit, DirectoryAudit, OperationLog, FormConfigurationAudit):
            model.objects.filter(project_id_value=project.pk).delete()
        FormConfigurationAudit.objects.filter(table_id_value__in=owned.get(BusinessTable, set())).delete()
    cleanup(deletion)
    return {'deleted': True, 'cleanup_pending': deletion.status != 'completed', 'message': deletion.error}
