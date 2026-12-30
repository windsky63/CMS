"""Explicit, backed-up in-place conversion of text status fields to booleans."""
from platform_core.role_access import permission_read
from copy import deepcopy
import hashlib
import json

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.utils import timezone

from pipecloud.models import BusinessTable, BusinessTableRow, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from pipecloud.services.rbac import require_permission
from . import files, record_lifecycle
from .form_access import resolve
from .models import BooleanFieldUpgrade, FileReference, FormConfigurationAudit, RecordRevision
from .schema_upgrade import lock

TRUE = {'true', '1', 't', 'yes', 'y', '是', '真', '完成', '已完成', 'done', 'finished'}
FALSE = {'false', '0', 'f', 'no', 'n', '否', '假', '未完成', '未', '进行中', 'pending'}


def boolean_value(value):
    if value is None or isinstance(value, str) and not value.strip():
        return None
    if type(value) is bool:
        return value
    if type(value) in (int, float) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in TRUE:
            return True
        if text in FALSE:
            return False
    raise ValidationError('无法识别的布尔状态，必须先人工核对')


@permission_read()
def _owner(ctx, table_id):
    for code in ('form.view', 'form.design', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    table = resolve(ctx.project, table_id, write=True)
    from .role_access import require
    for code in ('form.view', 'form.design', 'form.record.edit'): require(ctx.user, ctx.project, code, table)
    if table.project_id != ctx.project.pk:
        raise PermissionDenied('字段类型只能由表单所属应用升级')
    return table


def _rows(table):
    return list(BusinessTableRow.all_objects.filter(table=table).select_related('platform_metadata').order_by('pk'))


def _fingerprint(rows):
    data = [(row.pk, row.revision, row.values) for row in rows]
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def inspect(ctx, table_id, field_key, revision):
    table = _owner(ctx, table_id)
    if table.schema_busy or table.revision != revision:
        raise ValidationError('表单结构已变化或正在升级，请刷新')
    field = next((field for field in table.fields if field['key'] == field_key), None)
    if not field or field['type'] != 'text' or field.get('unique') or any(field.get(key) for key in ('reference', 'lookup', 'control')):
        raise ValidationError('本升级仅支持非唯一、无关联的原生文本状态字段')
    rows = _rows(table)
    if len(rows) > 50000:
        raise ValidationError('单个状态字段升级最多 50000 条，请制定更大规模的升级方案')
    counts = {'true': 0, 'false': 0, 'empty': 0}
    errors = []
    physical = dict(storage.table_model(table).objects.values_list('pk', field_key))
    if set(physical) != {row.pk for row in rows}:
        raise ValidationError('物理表与业务记录标识不一致，不能自动升级')
    for row in rows:
        try:
            value = forms.normalize({**field, 'type': 'boolean'}, boolean_value(row.values.get(field_key)))
            if value is not boolean_value(physical[row.pk]):
                raise ValidationError('物理表与业务记录值不一致')
            counts['empty' if value is None else 'true' if value else 'false'] += 1
        except (ValidationError, ValueError) as exc:
            if len(errors) < 20:
                errors.append({'row_id': row.pk, 'value': row.values.get(field_key), 'error': str(exc)})
    return {'table_id': table.pk, 'field': field_key, 'revision': table.revision, 'rows': len(rows),
            'counts': counts, 'errors': errors, 'can_apply': not errors, 'fingerprint': _fingerprint(rows)}


def propose(ctx, table_id, field_key, revision):
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        report = inspect(ctx, table_id, field_key, revision)
        if report['errors']:
            raise ValidationError([f'记录 {item["row_id"]} 的状态无法转换：{item["value"]!r}' for item in report['errors']])
        table = _owner(ctx, table_id)
        rows = _rows(table)
        target = deepcopy(table.fields)
        for field in target:
            if field['key'] == field_key:
                field['type'] = 'boolean'
        target = forms.validate_fields(ctx.project, target, table)
        backup_data = {'table_id': table.pk, 'field': field_key, 'fields': table.fields, 'revision': table.revision,
                       'rows': [{'id': row.pk, 'revision': row.revision, 'value': row.values.get(field_key)} for row in rows]}
        content = ContentFile(json.dumps(backup_data, ensure_ascii=False, allow_nan=False).encode(), name=f'field-backup-{table.pk}-{field_key}.json')
        stored = files.generate(ctx, content, table.pk)
        plan = BooleanFieldUpgrade.objects.create(table=table, actor=ctx.user, field_key=field_key,
            before={**report, 'fields': table.fields}, target_fields=target, backup_id=stored['id'], fingerprint=report['fingerprint'])
        # Backups remain protected even when all source records are in the trash.
        FileReference.objects.bulk_create([FileReference(file_id=stored['id'], row=row, field=field_key) for row in rows])
        return plan


def payload(plan):
    return {'id': plan.pk, 'status': plan.status, 'field': plan.field_key, 'rows': plan.before['rows'],
            'counts': plan.before['counts'], 'processed': plan.processed, 'backup_id': plan.backup_id, 'error': plan.error}


def _plan(ctx, plan_id):
    plan = BooleanFieldUpgrade.objects.select_related('table').get(pk=plan_id, table__project=ctx.project)
    _owner(ctx, plan.table_id)
    if plan.actor_id != ctx.user.pk and not ctx.user.is_superuser:
        raise PermissionDenied('无权执行其他用户的字段升级')
    return plan


def apply(ctx, plan_id, job=None):
    if connection.in_atomic_block:
        raise ValidationError('MySQL 字段升级必须在外层事务外执行')
    plan = _plan(ctx, plan_id)
    if plan.status == 'completed':
        return plan
    if plan.before['rows'] > 500 and job is None:
        raise ValidationError('超过 500 条的转换必须通过后台任务执行')
    with lock(plan.table_id):
        table = _owner(ctx, plan.table_id)
        plan.refresh_from_db()
        _, stream = files.download(ctx, plan.backup_id, 1)
        try:
            backup = json.load(stream)
        finally:
            stream.close()
        originals = {row['id']: row for row in backup['rows']}
        def checkpoint():
            if job:
                job.checkpoint(min(95, 10 + int(plan.processed / max(1, plan.before['rows']) * 80)), '正在转换状态字段，表单暂时锁定')
        try:
            with transaction.atomic():
                Project.objects.select_for_update().get(pk=ctx.project.pk)
                table.refresh_from_db()
                if plan.status == 'proposed':
                    if table.schema_busy or table.fields != plan.before['fields'] or table.revision != plan.before['revision'] or _fingerprint(_rows(table)) != plan.fingerprint:
                        raise ValidationError('预览后结构或记录已变化，请重新预览升级')
                    table.schema_busy = True
                    table.save(update_fields=['schema_busy'])
                    plan.status = 'physical'
                    plan.save(update_fields=['status'])
                elif not table.schema_busy or table.fields not in (plan.before['fields'], plan.target_fields):
                    raise ValidationError('升级结构或锁定状态已变化，请核对后重试')
            checkpoint()
            if plan.status != 'data':
                values = [(key, boolean_value(row['value'])) for key, row in originals.items()]
                storage.stage_boolean_column(table, plan.field_key, plan.pk, values, checkpoint)
                storage.swap_boolean_column(table, plan.field_key, plan.pk)
            with transaction.atomic():
                Project.objects.select_for_update().get(pk=ctx.project.pk)
                table.refresh_from_db()
                if table.fields != plan.target_fields:
                    table.fields = plan.target_fields
                    table.revision = plan.before['revision'] + 1
                    table.save(update_fields=['fields', 'revision'])
                plan.status = 'data'
                plan.save(update_fields=['status'])
            while True:
                checkpoint()
                with job.atomic() if job else transaction.atomic():
                    Project.objects.select_for_update().get(pk=ctx.project.pk)
                    table.refresh_from_db()
                    if table.fields != plan.target_fields or not table.schema_busy or table.revision != plan.before['revision'] + 1:
                        raise ValidationError('转换期间表结构已变化')
                    batch = list(BusinessTableRow.all_objects.filter(table=table, pk__gt=plan.last_row_id).select_related('platform_metadata').order_by('pk')[:100])
                    if not batch:
                        break
                    history = []
                    for row in batch:
                        original = originals.get(row.pk)
                        if not original or row.revision != original['revision'] or row.values.get(plan.field_key) != original['value']:
                            raise ValidationError('转换期间记录已变化，升级已暂停')
                        previous = record_lifecycle.snapshot(row)
                        row.values = {**row.values, plan.field_key: boolean_value(original['value'])}
                        row.revision += 1
                        history.append(RecordRevision(table_id_value=table.pk, row_id_value=row.pk, project_id_value=ctx.project.pk,
                            access_project_id_value=ctx.project.pk, actor=ctx.user, actor_name=ctx.user.get_username(),
                            source='schema_upgrade', action='field_type_changed', previous=previous,
                            current=record_lifecycle.snapshot(row), schema_revision=table.revision))
                    BusinessTableRow.all_objects.bulk_update(batch, ['values', 'revision'], batch_size=100)
                    RecordRevision.objects.bulk_create(history)
                    plan.processed += len(batch)
                    plan.last_row_id = batch[-1].pk
                    plan.save(update_fields=['processed', 'last_row_id'])
            if plan.processed != plan.before['rows']:
                raise ValidationError('转换记录数与备份不一致')
            expected = {key: boolean_value(row['value']) for key, row in originals.items()}
            actual = dict(storage.table_model(table).objects.values_list('pk', plan.field_key))
            if actual != expected:
                raise ValidationError('物理字段转换结果与备份不一致，升级已暂停')
            storage.finish_boolean_column(table, plan.field_key, plan.pk)
            with job.atomic() if job else transaction.atomic():
                Project.objects.select_for_update().get(pk=ctx.project.pk)
                table.schema_busy = False
                table.save(update_fields=['schema_busy'])
                plan.status = 'completed'
                plan.error = ''
                plan.completed_at = timezone.now()
                plan.save(update_fields=['status', 'error', 'completed_at'])
                FormConfigurationAudit.objects.create(project_id_value=ctx.project.pk, table_id_value=table.pk, actor=ctx.user,
                    kind='field_type_upgrade', previous=plan.before, current={'fields': table.fields, 'revision': table.revision,
                        'plan_id': plan.pk, 'backup_id': plan.backup_id, 'processed': plan.processed})
                if job:
                    job.complete({'field_upgrade': payload(plan)})
            return plan
        except Exception as exc:
            plan.error = str(exc)[:2000]
            plan.save(update_fields=['error'])
            raise


def authorize_job(ctx, payload):
    if not isinstance(payload, dict) or set(payload) != {'plan_id'} or type(payload['plan_id']) is not int:
        raise ValidationError('字段升级任务参数无效')
    return _plan(ctx, payload['plan_id'])


def execute_job(job, body):
    authorize_job(job.context, body)
    plan = apply(job.context, body['plan_id'], job)
    return {'field_upgrade': payload(plan)}
