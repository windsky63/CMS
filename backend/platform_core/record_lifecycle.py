"""Common mutation enforcement and history, also used by legacy form endpoints."""
from platform_core.role_access import permission_read
from copy import deepcopy
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from pipecloud.models import BusinessTableRow, Project
from pipecloud.services import business_table_storage as storage
from .record_context import current, mutation
from .models import RecordMetadata, RecordRevision
from . import data_access as permissions, record_rules


def check_before(project, table, values, row=None):
    record_rules.assert_mutable(table, row)
    previous = dict(row.values) if row else {}
    config = record_rules.behavior(table)
    calculated = set(config.formulas) if config else set()
    permissions.check_write(project, current().actor, table, {k:v for k,v in values.items() if k not in calculated}, previous, row)
    record_rules.validate_record(table, values, previous, row)


def snapshot(row):
    meta = getattr(row, 'platform_metadata', None)
    return {'id': row.pk, 'revision': row.revision, 'values': deepcopy(row.values),
            'state': meta.state if meta else 'draft', 'deleted': bool(meta and meta.deleted_at)}


def audit(project, table, row, action, previous):
    context = current(); actor = context.actor
    revision=RecordRevision.objects.create(table_id_value=table.pk, row_id_value=row.pk, project_id_value=table.project_id,
        access_project_id_value=project.pk, actor=actor, actor_name=actor.get_username() if actor else '',
        source=context.source, action=context.action or action, previous=previous, current=snapshot(row), schema_revision=table.revision)
    from .events import publish
    publish('record.' + action, table_id=table.pk, row_id=row.pk, project_id=project.pk,
            actor_id=actor.pk if actor else None, revision=row.revision)
    return revision.pk


def after_save(project, table, row, previous):
    actor = current().actor
    meta, created = RecordMetadata.objects.get_or_create(row=row, defaults={'created_by': actor, 'updated_by': actor})
    if not created:
        meta.updated_by = actor; meta.save(update_fields=['updated_by'])
    row.platform_metadata=meta
    action = 'update' if previous else 'create'
    if not permissions.scoped_rows(project, actor, table, action).filter(pk=row.pk).exists():
        raise PermissionDenied('写入结果超出允许的记录范围')
    row._platform_revision_id=audit(project, table, row, 'updated' if previous else 'created', previous)


def after_create_many(project, table, rows):
    """Keep the same creation snapshots and outbox inside the caller's transaction."""
    context = current(); actor = context.actor
    metadata = [RecordMetadata(row=row, created_by=actor, updated_by=actor) for row in rows]
    RecordMetadata.objects.bulk_create(metadata, batch_size=500)
    for row, meta in zip(rows, metadata):
        row.platform_metadata = meta
    ids = [row.pk for row in rows]
    if permissions.scoped_rows(project, actor, table, 'create').filter(pk__in=ids).count() != len(rows):
        raise PermissionDenied('写入结果超出允许的记录范围')
    revisions = [RecordRevision(table_id_value=table.pk, row_id_value=row.pk,
        project_id_value=table.project_id, access_project_id_value=project.pk,
        actor=actor, actor_name=actor.get_username() if actor else '', source=context.source,
        action=context.action or 'created', previous={}, current=snapshot(row), schema_revision=table.revision)
        for row in rows]
    RecordRevision.objects.bulk_create(revisions, batch_size=500)
    # MySQL does not return bulk auto IDs. New row IDs identify these revisions
    # without assuming a contiguous auto-increment allocation.
    revision_ids = dict(RecordRevision.objects.filter(table_id_value=table.pk,
        row_id_value__in=ids).values_list('row_id_value', 'pk'))
    for row in rows:
        row._platform_revision_id = revision_ids[row.pk]
    from .events import publish_many
    publish_many('record.created', [dict(table_id=table.pk, row_id=row.pk, project_id=project.pk,
        actor_id=actor.pk if actor else None, revision=row.revision) for row in rows])


def after_update_many(project, table, rows, previous):
    context = current(); actor = context.actor
    existing, missing = [], []
    for row in rows:
        meta = getattr(row, 'platform_metadata', None)
        if meta is None:
            meta = RecordMetadata(row=row, created_by=actor, updated_by=actor)
            missing.append(meta)
        else:
            meta.updated_by = actor
            existing.append(meta)
        row.platform_metadata = meta
    if missing: RecordMetadata.objects.bulk_create(missing, batch_size=500)
    if existing: RecordMetadata.objects.bulk_update(existing, ['updated_by'], batch_size=500)
    ids = [row.pk for row in rows]
    if permissions.scoped_rows(project, actor, table, 'update').filter(pk__in=ids).count() != len(rows):
        raise PermissionDenied('写入结果超出允许的记录范围')
    last_id = (RecordRevision.objects.filter(table_id_value=table.pk).order_by('-pk')
               .values_list('pk', flat=True).first() or 0)
    RecordRevision.objects.bulk_create([RecordRevision(table_id_value=table.pk, row_id_value=row.pk,
        project_id_value=table.project_id, access_project_id_value=project.pk, actor=actor,
        actor_name=actor.get_username() if actor else '', source=context.source,
        action=context.action or 'updated', previous=before, current=snapshot(row), schema_revision=table.revision)
        for row, before in zip(rows, previous)], batch_size=500)
    revision_ids = dict(RecordRevision.objects.filter(table_id_value=table.pk, pk__gt=last_id,
        row_id_value__in=ids).values_list('row_id_value', 'pk'))
    for row in rows: row._platform_revision_id = revision_ids[row.pk]
    from .events import publish_many
    publish_many('record.updated', [dict(table_id=table.pk, row_id=row.pk, project_id=project.pk,
        actor_id=actor.pk if actor else None, revision=row.revision) for row in rows])


def trash_summary(table):
    from pipecloud.models import BusinessTable
    from django.db.models import Count, Q
    data = BusinessTable.objects.filter(pk=table.pk).annotate(
        total=Count('rows', filter=Q(rows__platform_metadata__deleted_at__isnull=False))
    ).values('trash_revision','total').get()
    return {'count': data['total'], 'version': f"{table.pk}:{data['trash_revision']}"}


def bump_trash(table):
    from django.db.models import F
    from pipecloud.models import BusinessTable
    BusinessTable.objects.filter(pk=table.pk).update(trash_revision=F('trash_revision') + 1)


@permission_read()
def check_empty_request(project, actor, table, version):
    if not actor or not table or not table.recycle_bin_enabled or table.project_id != project.pk:
        raise PermissionDenied('只允许所属应用清空已启用的回收站')
    from .role_access import require
    require(actor, project, 'form.design', table)
    permissions.authorize(project, actor, table, 'purge')
    from pipecloud.models import BusinessTable
    revision = BusinessTable.objects.values_list('trash_revision', flat=True).get(pk=table.pk)
    if version != f"{table.pk}:{revision}":
        raise ValidationError('回收站内容已变化，请重新选择关闭时的处理方式')


@transaction.atomic
def empty_and_disable(project, actor, table, version):
    # Keep the setting and every deletion in a single transaction, after successful DDL.
    Project.objects.select_for_update().get(pk=project.pk)
    revision = table.revision
    table.refresh_from_db()
    if table.revision != revision: raise ValidationError('表单设计已变化，请刷新')
    check_empty_request(project, actor, table, version)
    rows = BusinessTableRow.all_objects.filter(table=table, platform_metadata__deleted_at__isnull=False)
    while True:
        batch = list(rows.order_by('pk').values('id','revision')[:500])
        if not batch: break
        delete_many(project, actor, table.pk, batch, purge=True)
    table.recycle_bin_enabled = False
    # A list loaded while DDL or backfill was running still advertised soft deletion.
    table.revision += 1
    table.save(update_fields=['recycle_bin_enabled', 'revision'])


def delete(project, actor, table_id, row_id, revision, purge=False, *, schema_revision=None):
    permanent = delete_many(project, actor, table_id, [{'id':row_id,'revision':revision}],
                            purge=purge, schema_revision=schema_revision)
    return {'deleted': True, 'purged': permanent, 'id': row_id}


def delete_many(project, actor, table_id, records, *, purge=False, schema_revision=None):
    from .write_preparation import prepared_writes
    from .form_access import resolve
    records = list(records)
    if not records: return
    if len({r['id'] for r in records}) != len(records):
        raise ValidationError('批量记录不能重复')
    with prepared_writes(project, [table_id]):
        table = resolve(project, table_id, write=True)
        if table.schema_busy:
            raise ValidationError('表结构正在升级，暂时不能删除或清理记录')
        if schema_revision is not None and (type(schema_revision) is not int or schema_revision != table.revision):
            raise ValidationError('表单设置已变化，请刷新后重新确认删除')
        if purge and not table.recycle_bin_enabled:
            raise ValidationError('表单未启用回收站')
        # Unknown hooks may inspect changes made by preceding rows.
        size = 500 if record_rules.supports_batch_creation() else 1
        permanent = purge or not table.recycle_bin_enabled
        query = permissions.scoped_rows(project, actor, table, 'purge' if purge else 'delete', include_deleted=purge)
        for start in range(0, len(records), size):
            _delete_batch(project, actor, table, query, records[start:start+size], purge, permanent)
        if table.recycle_bin_enabled: bump_trash(table)
        return permanent


def _delete_batch(project, actor, table, query, records, purge, permanent):
    from django.db.models import Exists, OuterRef
    from pipecloud.models import WorkflowInstance, BusinessTableLink
    from .events import publish_many
    ids = [item['id'] for item in records]
    rows = query.filter(pk__in=ids).select_related('platform_metadata').annotate(
        _platform_workflow_locked=Exists(WorkflowInstance.objects.filter(
            row_id=OuterRef('pk'), status__in=['running','approved'])),
        linked=Exists(BusinessTableLink.objects.filter(target_id=OuterRef('pk'))))
    found = {row.pk:row for row in rows}
    if len(found) != len(ids): raise BusinessTableRow.DoesNotExist('记录不存在')
    # A self-referencing tree may need child-before-parent deletion.
    if permanent and len(ids)>1 and any(row.linked for row in found.values()):
        for item in records:
            _delete_batch(project,actor,table,query,[item],purge,permanent)
        return
    action = 'purged' if permanent else 'deleted'
    revisions, events, existing, missing = [], [], [], []
    now = timezone.now()
    for item in records:
        row = found[item['id']]
        if type(item.get('revision')) is not int or item['revision'] != row.revision:
            raise ValidationError('记录已被修改，请刷新后重试')
        if row.linked: raise ValidationError('记录仍被其他表单关联')
        record_rules.assert_mutable(table, row, deleting=True)
        with mutation(actor, project, source=current().source):
            record_rules.validate_record(table, row.values, row.values, row, deleting=True)
        before = snapshot(row)
        if purge and not before['deleted']: raise ValidationError('只允许永久清理回收站中的记录')
        if not permanent:
            meta = getattr(row, 'platform_metadata', None)
            if meta is None:
                meta = RecordMetadata(row=row)
                missing.append(meta)
            else:
                existing.append(meta)
            meta.deleted_at = now
            meta.deleted_by = meta.updated_by = actor
            row.platform_metadata = meta
            row.revision += 1
        revisions.append(RecordRevision(table_id_value=table.pk, row_id_value=row.pk,
            project_id_value=table.project_id, access_project_id_value=project.pk, actor=actor,
            actor_name=actor.get_username() if actor else '', source=current().source,
            action=action, previous=before, current=snapshot(row), schema_revision=table.revision))
        events.append(dict(table_id=table.pk, row_id=row.pk, project_id=project.pk,
                           actor_id=actor.pk if actor else None, revision=row.revision))
    if permanent:
        storage.delete_rows(table, ids)
        BusinessTableRow.all_objects.filter(table=table,pk__in=ids).delete()
    else:
        if missing: RecordMetadata.objects.bulk_create(missing)
        if existing: RecordMetadata.objects.bulk_update(existing, ['deleted_at','deleted_by','updated_by'])
        BusinessTableRow.all_objects.bulk_update(list(found.values()), ['revision'])
    RecordRevision.objects.bulk_create(revisions, batch_size=500)
    publish_many('record.' + action, events)


@transaction.atomic
def restore(project, actor, table_id, row_id, revision, schema_revision):
    from .form_access import resolve
    from pipecloud.services.business_tables import save_row
    table = resolve(project, table_id, write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    table.refresh_from_db()
    if table.schema_busy:
        raise ValidationError('表结构正在升级，暂时不能恢复记录')
    if not table.recycle_bin_enabled: raise ValidationError('表单未启用回收站')
    row = permissions.scoped_rows(project, actor, table, 'restore', include_deleted=True).get(pk=row_id)
    meta = getattr(row, 'platform_metadata', None)
    if not meta or not meta.deleted_at: raise ValidationError('记录不在回收站')
    if row.revision != revision: raise ValidationError('记录版本已变化')
    previous=snapshot(row)
    bump_trash(table)
    meta.deleted_at = None; meta.deleted_by = None; meta.save(update_fields=['deleted_at','deleted_by'])
    with mutation(actor, project, source='restore', action='restore'):
        restored=save_row(project, table.pk, {'values': row.values, 'revision': revision, 'schemaRevision': schema_revision}, row.pk)
        RecordRevision.objects.filter(pk=restored._platform_revision_id).update(previous=previous)
        return restored
