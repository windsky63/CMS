"""Common mutation enforcement and history, also used by legacy form endpoints."""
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


@transaction.atomic
def delete(project, actor, table_id, row_id, revision, purge=False):
    from .form_access import resolve
    table = resolve(project, table_id, write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    table = resolve(project, table_id, write=True)
    if table.schema_busy:
        raise ValidationError('表结构正在升级，暂时不能删除或清理记录')
    action = 'purge' if purge else 'delete'
    row = permissions.scoped_rows(project, actor, table, action, include_deleted=purge).get(pk=row_id)
    if revision != row.revision: raise ValidationError('记录已被修改，请刷新后重试')
    if row.incoming_links.exists(): raise ValidationError('记录仍被其他表单关联')
    record_rules.assert_mutable(table, row, deleting=True)
    with mutation(actor, project, source=current().source):
        record_rules.validate_record(table, row.values, row.values, row, deleting=True)
        previous = snapshot(row)
        meta, _ = RecordMetadata.objects.get_or_create(row=row)
        row.platform_metadata=meta
        if purge:
            if not meta.deleted_at: raise ValidationError('只允许永久清理回收站中的记录')
            audit(project, table, row, 'purged', previous)
            storage.delete_row(table, row)
            row.delete()
        else:
            meta.deleted_at = timezone.now(); meta.deleted_by = actor; meta.updated_by = actor
            meta.save(); row.revision += 1; row.save(update_fields=['revision'])
            audit(project, table, row, 'deleted', previous)
    return {'deleted': True, 'purged': purge, 'id': row_id}


@transaction.atomic
def restore(project, actor, table_id, row_id, revision, schema_revision):
    from .form_access import resolve
    from pipecloud.services.business_tables import save_row
    table = resolve(project, table_id, write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    table.refresh_from_db()
    if table.schema_busy:
        raise ValidationError('表结构正在升级，暂时不能恢复记录')
    row = permissions.scoped_rows(project, actor, table, 'restore', include_deleted=True).get(pk=row_id)
    meta = getattr(row, 'platform_metadata', None)
    if not meta or not meta.deleted_at: raise ValidationError('记录不在回收站')
    if row.revision != revision: raise ValidationError('记录版本已变化')
    previous=snapshot(row)
    meta.deleted_at = None; meta.deleted_by = None; meta.save(update_fields=['deleted_at','deleted_by'])
    with mutation(actor, project, source='restore', action='restore'):
        restored=save_row(project, table.pk, {'values': row.values, 'revision': revision, 'schemaRevision': schema_revision}, row.pk)
        RecordRevision.objects.filter(pk=restored._platform_revision_id).update(previous=previous)
        return restored
