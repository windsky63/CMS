"""Move and withdraw whole plans without losing record identities or original files."""
from copy import deepcopy
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from pipecloud.models import Project
from platform_core import record_lifecycle
from platform_core.record_context import mutation
from pipecloud.services.rbac import require_permission

from . import plan_queries as query
from .plan_execution import authorize, number, save, STATUS_FIELDS
from .services import process_sequence, role_spec
from .write_preparation import prepared_operation

DATE_FIELDS = {'anti-corrosion': 'anti_corrosion_date', 'cutting': 'cut_date', 'welding': 'weld_date'}
ORDER_FIELDS = {'anti-corrosion': 'anti_corrosion_order_no', 'cutting': 'cut_order_no', 'welding': 'weld_order_no'}


def related_rows(ctx, plan):
    files = plan['values'].get('files') or []
    source_repo, sources = query.rows(ctx, 'DataSourceFile')
    keys = {item['sourceKey'] for item in files}
    sources = [row for row in sources if row['values'].get('source_type') == 'plan' and row['values'].get('source_key') in keys]
    if len(sources) != len(keys):
        raise ValidationError('计划来源不完整，不能调整')
    identities = {row['values']['record_key'] for row in sources}
    groups = []
    for role in ('WeldingPlanRow', 'AntiCorrosionMaterialOrderRow'):
        repo, records = query.rows(ctx, role)
        groups.append((repo, [row for row in records if row['values'].get('source_file') in identities]))
    return source_repo, sources, groups


def check_unfinished(ctx, key, groups):
    seqs = set()
    for repo, records in groups:
        for row in records:
            values = row['values']
            if repo.role == 'AntiCorrosionMaterialOrderRow':
                if number(values.get('completed_area')) > 0:
                    raise ValidationError('计划已有防腐施工记录，不能移动或撤回')
                seqs.update(seq.strip() for seq in re.split(r'[,，、]', str(values.get('related_library_seqs') or '')) if seq.strip())
            else:
                if values.get(STATUS_FIELDS[key]) is True:
                    raise ValidationError('计划已有完成记录，不能移动或撤回')
                if values.get('library_seq'):
                    seqs.add(str(values['library_seq']))
    master_repo, masters = query.rows(ctx, 'MasterScheduleRow')
    masters = [row for row in masters if str(row['values'].get('library_seq')) in seqs]
    for row in masters:
        if row['values'].get(STATUS_FIELDS[key]) is True:
            raise ValidationError('计划关联工序已完成，不能移动或撤回')
    return master_repo, masters


def validate_dates(ctx, key, masters, target, *, withdraw=False):
    sequence = process_sequence(ctx)['sequence']
    order = ['anti-corrosion', 'cutting', 'welding'] if sequence == 'coating_before_welding' else ['cutting', 'welding', 'anti-corrosion']
    if sequence == 'no_fixed_order':
        order = ['cutting', 'welding']
    for row in masters:
        values = row['values']
        if key not in order:
            continue
        position = order.index(key)
        for other in order[position + 1:]:
            day = values.get(DATE_FIELDS[other])
            if day and day != '/':
                if withdraw:
                    raise ValidationError('已有下游工序计划，请先撤回下游计划')
                if target > query.date_text(day):
                    raise ValidationError('调整日期晚于下游工序，须先协调关联计划')
        if not withdraw:
            for other in order[:position]:
                day = values.get(DATE_FIELDS[other])
                if day and day != '/' and target < query.date_text(day):
                    raise ValidationError('调整日期早于前置工序，须先协调关联计划')


@transaction.atomic
@prepared_operation
def change(ctx, key, body, *, withdraw=False):
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    authorize(ctx)
    if key not in DATE_FIELDS or not isinstance(body, dict) or type(body.get('recordId')) is not int:
        raise ValidationError('计划调整参数无效')
    repo, records = query.rows(ctx, 'PlanRecord')
    plan = next((row for row in records if row['id'] == body['recordId'] and row['values'].get('plan_key') == key), None)
    if not plan:
        raise ValidationError('计划不存在或不属于当前应用和工序')
    if plan['revision'] != body.get('revision'):
        raise ValidationError('计划已更新，请刷新后重试')
    source_repo, sources, groups = related_rows(ctx, plan)
    master_repo, masters = check_unfinished(ctx, key, groups)
    target = None if withdraw else query.date_text(body.get('targetDate'))
    validate_dates(ctx, key, masters, target, withdraw=withdraw)
    if withdraw:
        require_permission(ctx.user, ctx.project, 'form.record.delete')
        # Keep source identities and immutable original file links, retiring only their active keys.
        for source in sources:
            save(source_repo, source, {'source_type': 'withdrawn-plan', 'source_key': f'withdrawn:{source["id"]}:{source["values"]["source_key"]}'}, source='pipecloud.compute')
        for target_repo, rows in (*groups, (repo, [plan])):
            for row in rows:
                with mutation(ctx.user, ctx.project, source='pipecloud.execution'):
                    record_lifecycle.delete(ctx.project, ctx.user, target_repo.table.pk, row['id'], row['revision'])
        for row in masters:
            changes = {DATE_FIELDS[key]: '', ORDER_FIELDS[key]: ''}
            if row['values'].get('production_start_stage') == key:
                changes.update(production_start_stage='', production_start_date='')
            save(master_repo, row, changes)
        return {'ok': True, 'recordId': plan['id'], 'deleted': True}
    if target == query.date_text(plan['values']['plan_date']):
        return {'ok': True, 'plan': query.plan_payload(plan)}
    if any(row['id'] != plan['id'] and row['values'].get('plan_key') == key and query.date_text(row['values']['plan_date']) == target for row in records):
        raise ValidationError('目标日期已有计划，不能覆盖')
    updated_files = deepcopy(plan['values']['files'])
    for file in updated_files:
        old_key = file['sourceKey']
        file['sourceKey'] = f'{key}:{target}:{file["name"]}'
        file['path'] = f'erp://plans/{key}/{target}/{file["name"]}'
        source = next(row for row in sources if row['values']['source_key'] == old_key)
        save(source_repo, source, {'source_key': file['sourceKey'], 'relative_path': file['path']}, source='pipecloud.compute')
    for target_repo, rows in groups:
        available = {field['key'] for field in role_spec(target_repo.role)['fields']}
        pending = []
        for row in rows:
            changes = {field: target for field in ('plan_date', 'plan_folder', DATE_FIELDS[key], 'commission_date' if key == 'anti-corrosion' else DATE_FIELDS[key]) if field in available}
            pending.append({'id':row['id'],'revision':row['revision'],'values':changes})
        for _ in target_repo.save_batches(pending, schema_revision=target_repo.table.revision, source='pipecloud.execution'): pass
    pending = []
    for row in masters:
        changes = {DATE_FIELDS[key]: target}
        if row['values'].get('production_start_stage') == key:
            changes['production_start_date'] = target
        pending.append({'id':row['id'],'revision':row['revision'],'values':changes})
    for _ in master_repo.save_batches(pending, schema_revision=master_repo.table.revision, source='pipecloud.execution'): pass
    saved = save(repo, plan, {'plan_date': target, 'plan_folder': target, 'relative_path': f'erp://plans/{key}/{target}',
                            'files': updated_files, 'folder_updated_at': timezone.now().timestamp()})
    return {'ok': True, 'plan': query.plan_payload({'id': saved.pk, 'revision': saved.revision, 'values': repo.values(saved)})}
