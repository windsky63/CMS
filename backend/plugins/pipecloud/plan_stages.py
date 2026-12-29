"""Version-checked plan credentials; confirmation is the only publishing operation."""
import json

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from pipecloud.models import BusinessTable, Project
from platform_core import files
from . import form_frames
from .models import PlanStage
from .plan_jobs import WRITE_ROLES, fingerprint, write_permissions
from .services import Repository
from .write_preparation import prepared_operation


def get(ctx, token, *, locked=False):
    if not token:
        raise ValidationError('缺少待确认计划标识')
    query = PlanStage.objects.select_for_update() if locked else PlanStage.objects
    stage = query.get(pk=token, project=ctx.project)
    if stage.actor_id != ctx.user.pk and not ctx.user.is_superuser:
        raise PermissionDenied('无权操作其他用户的待确认计划')
    return stage


def contents(ctx, stage):
    if not stage.file_id:
        raise ValidationError('待确认计划文件已清理，请重新生成')
    _, content = files.download(ctx, stage.file_id, 1)
    try:
        return json.load(content)
    finally:
        content.close()


def preview(ctx, token, file_id=None, sheet=None):
    stage = get(ctx, token)
    if stage.status not in ('ready', 'committed') or stage.status == 'ready' and stage.expires_at <= timezone.now():
        raise ValidationError('待确认计划已放弃或过期，请重新生成')
    outputs = contents(ctx, stage)
    output = next((item for item in outputs if item['id'] == str(file_id)), None) if file_id is not None else outputs[0]
    if output is None:
        raise ValidationError('文件不属于当前待确认计划')
    selected = sheet or next(iter(output['sheets']))
    if selected not in output['sheets']:
        raise ValidationError('工作表不存在')
    data = output['sheets'][selected]
    return {'file': {'name': output['file_name'], 'path': output['id']}, 'sheet': selected,
            'sheets': list(output['sheets']), 'columns': data['columns'], 'rows': data['rows'], 'total': len(data['rows'])}


def validate_snapshot(ctx, stage):
    for role, binding in stage.bindings.items():
        active = Repository(ctx.project, ctx.user, role)
        if active.table.pk != binding['table_id'] or active.binding['fields'] != binding['fields']:
            raise ValidationError('生成后表单绑定已变化，请重新生成计划')
    for identity, expected in stage.snapshots.items():
        table = BusinessTable.objects.get(pk=identity, project=ctx.project)
        if table.revision != expected['revision'] or fingerprint(table.rows.order_by('pk').values_list('pk', 'revision')) != expected['fingerprint']:
            raise ValidationError('生成后业务数据已变化，请重新生成；当前未写入正式计划')


@transaction.atomic
@prepared_operation
def commit(ctx, token):
    write_permissions(ctx)
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    stage = get(ctx, token, locked=True)
    if stage.status == 'committed':
        return stage.result
    if stage.status != 'ready' or stage.expires_at <= timezone.now():
        raise ValidationError('待确认计划已放弃或过期，请重新生成')
    validate_snapshot(ctx, stage)
    outputs = contents(ctx, stage)
    from .plan_storage import save_outputs
    with form_frames.session(ctx, action='plan_commit', write_roles=WRITE_ROLES):
        result = save_outputs(ctx, outputs, stage)
    stage.status = 'committed'
    stage.confirmed_at = timezone.now()
    stage.result = result
    stage.save(update_fields=['status', 'confirmed_at', 'result'])
    return result


@transaction.atomic
def discard(ctx, tokens):
    write_permissions(ctx)
    if not isinstance(tokens, list) or not 1 <= len(tokens) <= 120 or any(not isinstance(token, str) for token in tokens):
        raise ValidationError('待放弃计划列表无效')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    count = 0
    for token in dict.fromkeys(tokens):
        stage = get(ctx, token, locked=True)
        if stage.status == 'ready':
            stage.status = 'discarded'
            stage.save(update_fields=['status'])
            item = files.get(ctx, stage.file_id, write=True, include_deleted=True)
            if not item.deleted_at:
                files.change_deleted(ctx, item.pk, item.revision, deleted=True)
            count += 1
    return {'ok': True, 'discardedCount': count}
