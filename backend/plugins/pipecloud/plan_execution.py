"""Versioned construction completion, status propagation and inventory in one transaction."""
from platform_core.role_access import permission_read
from decimal import Decimal, InvalidOperation
import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core.form_access import resolve

from . import plan_queries
from .services import Repository, role_spec, process_sequence
from .write_preparation import prepared_operation

STATUS_FIELDS = {'cutting': 'material_cutting_status', 'welding': 'completed_flag',
                 'anti-corrosion': 'material_anti_corrosion_status'}
PRIMARY_FILES = {'cutting': '下料排产单.xlsx', 'welding': '管段焊口表.xlsx', 'anti-corrosion': '防腐材料单.xlsx'}
WRITE_ROLES = ('PlanRecord', 'WeldingPlanRow', 'AntiCorrosionMaterialOrderRow', 'WeldLibraryRow',
               'WeldStatusRow', 'MasterScheduleRow', 'PipeMaterialRow', 'FittingMaterialRow', 'MaterialStockMovement')


def number(value):
    try:
        result = Decimal(str(value or '0').replace(',', ''))
    except (InvalidOperation, ValueError):
        raise ValidationError('完成数量须为有效数字')
    if not result.is_finite() or result < 0:
        raise ValidationError('完成数量须为非负有限数字')
    return result


def save(repo, row, values, source='pipecloud.execution'):
    return repo.save(values, row_id=row['id'], revision=row['revision'], schema_revision=repo.table.revision, source=source)


@permission_read()
def authorize(ctx):
    from platform_core.applications import require_application
    require_application(ctx.project, ctx.user, 'pipecloud')
    for code in ('pipecloud.run', 'form.view', 'form.record.edit', 'form.record.create'):
        require_permission(ctx.user, ctx.project, code)
    for role in WRITE_ROLES:
        resolve(ctx.project, Repository(ctx.project, ctx.user, role).table.pk, write=True)


def ledger(ctx, repo, row, source_file, amount, kind, operation):
    movements = Repository(ctx.project, ctx.user, 'MaterialStockMovement')
    movements.save({'source_file': source_file, 'pipe_row' if repo.role == 'PipeMaterialRow' else 'fitting_row': row['values']['record_key'],
                    'quantity_delta': str(amount), 'movement_type': kind, 'receipt_key': operation,
                    'created_at': timezone.now().isoformat()}, schema_revision=movements.table.revision, source='pipecloud.inventory')


def sync_status(ctx, key, completed):
    field = STATUS_FIELDS[key]
    for role in ('WeldStatusRow', 'WeldLibraryRow', 'MasterScheduleRow'):
        repo, records = plan_queries.rows(ctx, role, filters={'library_seq__in': list(completed)})
        existing = {row['values'].get('library_seq'): row for row in records}
        pending = []
        for seq in completed:
            row = existing.get(seq)
            if row and row['values'].get(field) is not True:
                pending.append({'id':row['id'], 'revision':row['revision'], 'values':{field:True}})
            elif not row and role == 'WeldStatusRow':
                pending.append({'values':{'library_seq':seq, field:True}})
        for _ in repo.save_batches(pending, schema_revision=repo.table.revision, source='pipecloud.execution'): pass


def consume(ctx, completed, operation):
    require_coating = process_sequence(ctx)['sequence'] == 'coating_before_welding'
    _, statuses = plan_queries.rows(ctx, 'WeldStatusRow')
    old_status = {row['values']['library_seq']: row['values'] for row in statuses}
    fresh = {seq for seq in completed if old_status.get(seq, {}).get('completed_flag') is not True}
    _, details = plan_queries.rows(ctx, 'MaterialMatchDetailRow')
    _, sources = plan_queries.rows(ctx, 'DataSourceFile')
    source_keys = {row['values']['record_key']: row['values']['source_key'] for row in sources}
    pools = {}
    matched = set()
    for detail in details:
        values = detail['values']; seq = values.get('library_seq')
        if seq not in fresh or values.get('match_result') != '可预排产' or source_keys.get(values.get('source_file')) != 'material-locking':
            continue
        kind = str(values.get('material_type') or '')
        anti = kind.startswith('防腐')
        if anti and require_coating and not old_status.get(seq, {}).get('material_anti_corrosion_status'):
            raise ValidationError(f'焊口 {seq} 的防腐材料未完成防腐，未保存施工完成状态')
        if '管子' in kind:
            role, field, identity = 'PipeMaterialRow', 'pipe_no', str(values.get('matched_inventory_key') or '').strip()
            match = re.search(r'占用\s*([0-9]+(?:\.[0-9]+)?)\s*米', str(values.get('match_note') or ''))
            quantity = number(match.group(1) if match else values.get('matched_qty'))
            source_key = 'anti-pipe-library' if anti else 'pipe-library'
        elif '管件法兰' in kind:
            role, field, identity = 'FittingMaterialRow', 'material_code', str(values.get('material_code') or '').strip()
            quantity = number(values.get('matched_qty'))
            source_key = 'anti-fitting-library' if anti else 'fitting-library'
        else:
            raise ValidationError('材料匹配明细含不支持的材料类型')
        if quantity <= 0:
            raise ValidationError('材料匹配明细的占用数量无效')
        if role not in pools:
            pools[role] = plan_queries.rows(ctx, role)
        repo, stocks = pools[role]
        matches = [row for row in stocks if str(row['values'].get(field)) == identity
                   and source_keys.get(row['values'].get('source_file')) == source_key]
        if len(matches) != 1:
            raise ValidationError('材料占用对应的库存不存在或不唯一')
        stock = matches[0]; previous = stock['values']
        coated = number(previous.get('coated_locked_qty')) if anti else Decimal(0)
        uncoated = number(previous.get('uncoated_locked_qty')) if anti else Decimal(0)
        available = coated if anti and require_coating else coated + uncoated if anti else number(previous.get('locked_qty'))
        if available < quantity:
            raise ValidationError('材料锁定数量不足，未保存施工完成状态')
        changes = {'used_qty': str(number(previous.get('used_qty')) + quantity)}
        if anti:
            coated_used = min(coated, quantity)
            changes['coated_locked_qty'] = str(coated - coated_used)
            changes['uncoated_locked_qty'] = str(uncoated - (quantity - coated_used))
        else:
            changes['locked_qty'] = str(available - quantity)
        saved = save(repo, stock, changes, source='pipecloud.inventory')
        ledger(ctx, repo, stock, values['source_file'], -quantity, 'welding_use', operation)
        stock.update(revision=saved.revision, values=repo.values(saved))
        matched.add(seq)
    if fresh - matched:
        raise ValidationError('焊口缺少有效材料占用明细，未保存施工完成状态')


def coat(ctx, row, operation):
    values = row['values']
    material_type = str(values.get('material_type') or '')
    role = 'PipeMaterialRow' if '管子' in material_type else 'FittingMaterialRow' if '管件法兰' in material_type else None
    if role is None:
        raise ValidationError('防腐材料类型无效')
    field = 'pipe_no' if role == 'PipeMaterialRow' else 'material_code'
    identity = str(values.get('matched_resource') if field == 'pipe_no' else values.get('material_code'))
    from pipecloud.services.business_tables import normalize
    repo = Repository(ctx.project, ctx.user, role)
    target_field = next(item for item in repo.table.fields if item['key'] == repo.binding['fields'][field])
    _, sources = plan_queries.rows(ctx, 'DataSourceFile', filters={'source_key':
        'anti-pipe-library' if field == 'pipe_no' else 'anti-fitting-library'})
    allowed = {source['values']['record_key'] for source in sources if source['values'].get('source_key') ==
               ('anti-pipe-library' if field == 'pipe_no' else 'anti-fitting-library')}
    _, stocks = plan_queries.rows(ctx, role, repo=repo, filters={field: normalize(target_field, identity), 'source_file__in': list(allowed)})
    matches = [stock for stock in stocks if str(stock['values'].get(field)) == identity and stock['values'].get('source_file') in allowed]
    if len(matches) != 1:
        raise ValidationError('防腐材料对应库存不存在或不唯一')
    stock = matches[0]; previous = stock['values']
    uncoated = number(previous.get('uncoated_locked_qty'))
    converted = uncoated if field == 'pipe_no' else min(uncoated, number(values.get('commission_qty')))
    # Matching already removes reservations from available stock/remaining pipe length.
    available = number(previous.get('remaining_length')) if field == 'pipe_no' else number(previous.get('stock_qty'))
    changes = {'uncoated_locked_qty': str(uncoated - converted),
               'coated_locked_qty': str(number(previous.get('coated_locked_qty')) + converted)}
    if field == 'pipe_no':
        changes['anti_corrosion_stock_qty'] = str(available)
    elif number(previous.get('locked_qty')) == 0:
        changes['anti_corrosion_stock_qty'] = str(min(available, number(values.get('commission_qty'))))
    save(repo, stock, changes, source='pipecloud.inventory')
    ledger(ctx, repo, stock, values['source_file'], converted, 'coating_complete', operation)


@transaction.atomic
@prepared_operation
def save_file(ctx, key, params, body, *, business_day=None):
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    authorize(ctx)
    if not isinstance(body, dict):
        raise ValidationError('计划保存参数无效')
    plan_repo, plan, repo, records, payload = plan_queries.resolve_file(ctx, key, params, body.get('sheet'))
    if plan_queries.date_text(plan['values']['plan_date']) != (business_day or timezone.localdate().strftime('%Y%m%d')):
        raise ValidationError('只能维护今日计划的施工完成情况，历史和未来计划只读')
    if payload['name'] != PRIMARY_FILES[key]:
        raise ValidationError('辅助计划只读，请维护当前工序主单')
    if body.get('version') != payload['version']:
        raise ValidationError('计划或表结构已更新，请刷新工作表后重试')
    incoming = body.get('rows')
    if not isinstance(incoming, list) or len(incoming) != len(records):
        raise ValidationError('不能新增或删除计划行')
    field = 'completed_area' if key == 'anti-corrosion' else STATUS_FIELDS[key]
    label = next(item['label'] for item in role_spec(repo.role)['fields'] if item['key'] == field)
    completed = set()
    anti_changed = []
    pending = []
    for old, display, new in zip(records, payload['rows'], incoming):
        if not isinstance(new, dict) or set(new) != set(display) or any(new[column] != display[column] for column in display if column != label):
            raise ValidationError('只能修改当前工序完成字段，不能修改其他列、排序或替换计划行')
        value = new[label]
        previous = old['values'].get(field)
        if key == 'anti-corrosion':
            amount = number(value)
            commissioned = number(old['values'].get('commission_area'))
            if amount > commissioned or amount < number(previous):
                raise ValidationError('已完成面积不得减少或超过委托面积')
            is_complete = commissioned > 0 and amount == commissioned
            if is_complete and number(previous) != commissioned:
                anti_changed.append(old)
            value = str(amount)
        else:
            if type(value) is not bool and not (value is None and previous is None):
                raise ValidationError('施工完成状态须为布尔值')
            if previous is True and value is False:
                raise ValidationError('已完成施工不能直接撤销，请先核对下游工序和库存')
            is_complete = value
        if is_complete:
            if key == 'anti-corrosion':
                completed.update(seq.strip() for seq in re.split(r'[,，、]', str(old['values'].get('related_library_seqs') or '')) if seq.strip())
            elif seq := str(old['values'].get('library_seq') or '').strip():
                completed.add(seq)
        if value != previous:
            pending.append({'id':old['id'],'revision':old['revision'],'values':{field:value}})
    for _ in repo.save_batches(pending, schema_revision=repo.table.revision, source='pipecloud.execution'): pass
    if key == 'welding':
        _, welds = plan_queries.rows(ctx, 'WeldLibraryRow')
        state = {row['values']['library_seq']: row['values'] for row in welds}
        if any(not state.get(seq, {}).get('material_cutting_status') for seq in completed):
            raise ValidationError('焊接前须先完成下料')
        consume(ctx, completed, payload['version'])
    elif key == 'anti-corrosion':
        if process_sequence(ctx)['sequence'] == 'welding_before_coating':
            _, welds = plan_queries.rows(ctx, 'WeldLibraryRow')
            statuses = {row['values']['library_seq']: row['values'] for row in welds}
            if any(not statuses.get(seq, {}).get('completed_flag') for seq in completed):
                raise ValidationError('当前配置为先焊接后防腐，请先完成关联焊口焊接')
        for row in anti_changed:
            coat(ctx, row, payload['version'])
        # A weld is ready only after every commissioned material line is complete.
        _, all_orders = plan_queries.rows(ctx, 'AntiCorrosionMaterialOrderRow')
        for row in all_orders:
            values = row['values']
            if number(values.get('commission_area')) <= 0 or number(values.get('completed_area')) != number(values.get('commission_area')):
                completed.difference_update(seq.strip() for seq in re.split(r'[,，、]', str(values.get('related_library_seqs') or '')))
    sync_status(ctx, key, completed)
    save(plan_repo, plan, {'folder_updated_at': timezone.now().timestamp()})
    return plan_queries.resolve_file(ctx, key, params, body.get('sheet'))[-1]
