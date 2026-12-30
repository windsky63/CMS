"""Atomic arrival posting and reversal through CMS forms and private files."""
from platform_core.role_access import permission_read
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import PurePath
from uuid import uuid4
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from platform_core.imports import open_workbook
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files
from .models import ArrivalImport
from .services import Repository, role_spec
from .write_preparation import prepared_operation, prepared_business_writes

LIMIT = 10000
INTERNAL = {'record_key', 'source_file', 'sheet_name', 'row_index'}


def decimal(value):
    try:
        result = Decimal(str(value or 0))
    except (ValueError, TypeError, InvalidOperation) as exc:
        raise ValidationError('材料数量必须是有效数字') from exc
    if not result.is_finite():
        raise ValidationError('材料数量必须是有限数值')
    return result


@permission_read()
def authorize(ctx):
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)


def lock_resources(ctx):
    from platform_core.form_access import resolve
    roles = ('DataSourceFile', 'ArrivalOrderRow', 'ArrivalMaterialRow', 'PipeMaterialRow', 'FittingMaterialRow', 'MaterialStockMovement')
    owners = {ctx.project.pk}
    tables = {}
    for role in roles:
        repo = Repository(ctx.project, ctx.user, role)
        owners.add(resolve(ctx.project, repo.table.pk, write=True).project_id)
        tables[role] = repo.table.pk
    list(Project.objects.select_for_update().filter(pk__in=owners).order_by('pk'))
    if any(Repository(ctx.project, ctx.user, role).table.pk != table for role, table in tables.items()):
        raise ValidationError('业务表单绑定已变化，请刷新后重试')


def read_workbook(content):
    workbook = open_workbook(content, max_bytes=256 * 1024 * 1024, data_only=True)
    result = []; count = 0
    missing_codes = []
    try:
        for sheet in workbook:
            if (sheet.max_column or 0) > 1000 or (sheet.max_row or 0) > LIMIT + 1:
                raise ValidationError('到货工作表超过行列限制')
            iterator = sheet.iter_rows(values_only=True)
            header = [str(cell).strip() if cell is not None else '' for cell in next(iterator, [])]
            if not any(header): continue
            if len([key for key in header if key]) != len(set(key for key in header if key)):
                raise ValidationError(f'{sheet.title} 存在重复列名')
            role = 'ArrivalMaterialRow' if '材料代码（NCC文本）' in header or '材料代码' in header else 'ArrivalOrderRow'
            labels = {field['label']: field['key'] for field in role_spec(role)['fields'] if field['key'] not in INTERNAL}
            if role == 'ArrivalMaterialRow': labels['材料代码'] = 'material_code_ncc'
            unknown = [key for key in header if key and key not in labels]
            if unknown:
                raise ValidationError(f'{sheet.title} 包含尚未适配的到货字段：{"、".join(unknown)}，请先确认字段映射')
            mapped = [labels[key] for key in header if key]
            if len(mapped) != len(set(mapped)): raise ValidationError(f'{sheet.title} 存在指向同一业务字段的重复列')
            rows = []
            missing_rows = []
            for index, cells in enumerate(iterator, 2):
                if all(value is None or str(value).strip() == '' for value in cells): continue
                count += 1
                if count > LIMIT: raise ValidationError('单批到货单最多接受 10000 行')
                values = {labels[key]: value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip() if value is not None else ''
                          for key, value in zip(header, cells) if key}
                if role == 'ArrivalMaterialRow':
                    if not values.get('material_code_ncc'):
                        missing_rows.append(index)
                        continue
                    quantity = decimal(values.get('actual_arrival_qty'))
                    if quantity <= 0: quantity = decimal(values.get('shipment_qty'))
                    if quantity <= 0 or decimal(values.get('actual_arrival_qty')) < 0 or decimal(values.get('shipment_qty')) < 0:
                        raise ValidationError(f'{sheet.title} 第 {index} 行到货数量必须为正数')
                    pieces = decimal(values.get('pipe_count') or 1)
                    pipe = values.get('unit') == '米' or values.get('name') == '管子' or values.get('material_category') == '直管'
                    if pipe and (pieces < 1 or pieces != pieces.to_integral_value() or pieces > LIMIT):
                        raise ValidationError(f'{sheet.title} 第 {index} 行管子支数无效')
                rows.append(dict(values, sheet_name=sheet.title, row_index=index - 2))
            if missing_rows:
                numbers = '、'.join(map(str, missing_rows[:20]))
                summary = f'（共 {len(missing_rows)} 行）' if len(missing_rows) > 20 else ''
                missing_codes.append(f'{sheet.title} 第 {numbers} 行材料代码为空{summary}')
            result.append((role, rows))
    finally:
        workbook.close()
    if missing_codes:
        raise ValidationError(missing_codes)
    if not any(role == 'ArrivalMaterialRow' and rows for role, rows in result):
        raise ValidationError('到货单没有材料明细')
    return result


def source(ctx, key, name):
    repo = Repository(ctx.project, ctx.user, 'DataSourceFile')
    selected = next((row for row in repo.rows(limit=50001) if row['values'].get('source_type') == 'library' and row['values'].get('source_key') == key), None)
    if selected: return selected['values']['record_key']
    identity = f'stock-source:{uuid4().hex}'
    repo.save({'record_key': identity, 'source_type': 'library', 'source_key': key, 'display_name': name,
               'relative_path': f'erp://library/{key}'}, schema_revision=repo.table.revision, source='pipecloud.inventory')
    return identity


def movement(ctx, receipt, repo, row, quantity, kind):
    ledger = Repository(ctx.project, ctx.user, 'MaterialStockMovement')
    identity = row.values[repo.binding['fields']['record_key']]
    ledger.save({'source_file': receipt.source_key, 'pipe_row' if repo.role == 'PipeMaterialRow' else 'fitting_row': identity,
                 'quantity_delta': str(quantity), 'movement_type': kind, 'receipt_key': str(receipt.pk),
                 'created_at': timezone.now().isoformat()}, schema_revision=ledger.table.revision, source='pipecloud.inventory')


def post_inventory(ctx, receipt, rows):
    import pandas as pd
    from .algorithms.arrival.material_library_maintenance import (
        split_arrival_materials_by_anti_corrosion, build_pipe_material_library, build_fitting_flange_material_library,
        add_anti_corrosion_area, PIPE_STOCK_QTY_COL, STOCK_QTY_COL)
    pipe = Repository(ctx.project, ctx.user, 'PipeMaterialRow')
    fitting = Repository(ctx.project, ctx.user, 'FittingMaterialRow')
    existing_pipe = pipe.rows(limit=50001)
    if len(existing_pipe) > 50000: raise ValidationError('管子库存超过当前单次处理上限')
    next_pipe = max((int(decimal(row['values'].get('pipe_no'))) for row in existing_pipe), default=0)
    sources = {row['values']['record_key']: row['values'].get('source_key') for row in Repository(ctx.project, ctx.user, 'DataSourceFile').rows(limit=50001)}
    existing_fittings = {(sources.get(row['values'].get('source_file')), row['values'].get('material_code')): row for row in fitting.rows(limit=50001)}
    labels = {field['key']: field['label'] for field in role_spec('ArrivalMaterialRow')['fields'] if field['key'] not in INTERNAL}
    count = 0; source_cache = {}
    for item in rows:
        values = {labels[key]: item.get(key, '') for key in labels}
        values.update({'来源入库单文件': receipt.file.name, '入库日期': timezone.localdate().isoformat()})
        ordinary, coated = split_arrival_materials_by_anti_corrosion(pd.DataFrame([values]))
        anti = not coated.empty; frame = coated if anti else ordinary
        pipes = build_pipe_material_library(frame)
        fittings = build_fitting_flange_material_library(frame)
        if anti:
            pipes = add_anti_corrosion_area(pipes, PIPE_STOCK_QTY_COL)
            fittings = add_anti_corrosion_area(fittings, STOCK_QTY_COL)
        count += len(pipes) + len(fittings)
        if count > LIMIT: raise ValidationError('展开后的材料库存超过 10000 条，请拆分到货单')
        for repo, output in ((pipe, pipes), (fitting, fittings)):
            if output.empty: continue
            key = ('anti-' if anti else '') + ('pipe-library' if repo is pipe else 'fitting-library')
            if key not in source_cache:
                source_cache[key] = source(ctx, key, '防腐管子材料库' if anti and repo is pipe else '管子材料库' if repo is pipe else '防腐管件法兰材料库' if anti else '管件法兰材料库')
            source_key = source_cache[key]
            mapping = {field['label']: field['key'] for field in role_spec(repo.role)['fields'] if field['key'] not in INTERNAL}
            for record in json.loads(output.to_json(orient='records')):
                data = {mapping[label]: value for label, value in record.items() if label in mapping}
                quantity = decimal(data['stock_qty'])
                old = existing_fittings.get((key, data['material_code'])) if repo is fitting else None
                if old:
                    for field in ('unit', 'material', 'specification', 'wall_thickness', 'need_anti_corrosion'):
                        if str(old['values'].get(field) or '') != str(data.get(field) or ''):
                            raise ValidationError(f'材料 {data["material_code"]} 的规格、单位或防腐属性与已有库存不一致')
                    data = {'stock_qty': str(decimal(old['values'].get('stock_qty')) + quantity),
                            'source_arrival_file': '、'.join(dict.fromkeys(str(old['values'].get('source_arrival_file') or '').split('、') + [receipt.file.name]))}
                else:
                    data.update(record_key=f'stock:{uuid4().hex}', source_file=source_key, sheet_name='Sheet1')
                    if repo is pipe:
                        next_pipe += 1; data['pipe_no'] = next_pipe
                        data.update(original_length=str(quantity), remaining_length=str(quantity), cut_lengths='', loss_lengths='', consumed_lengths='', heat_no=item.get('heat_no', ''))
                row = repo.save(data, row_id=old['id'] if old else None, revision=old['revision'] if old else None,
                                schema_revision=repo.table.revision, source='pipecloud.inventory')
                movement(ctx, receipt, repo, row, quantity, 'arrival')
                if repo is fitting:
                    current = {field: row.values.get(mapped) for field, mapped in repo.binding['fields'].items()}
                    existing_fittings[(key, current['material_code'])] = {'id': row.pk, 'revision': row.revision, 'values': current}
    return count


def upload(ctx, uploaded):
    authorize(ctx)
    if not uploaded or len(uploaded) > 50: raise ValidationError('每次请选择 1 至 50 个到货文件')
    prepared = []; digests = set(); names = set()
    errors = []
    for content in uploaded:
        if PurePath(content.name).suffix.lower() != '.xlsx' or content.name.startswith('~$'):
            raise ValidationError('到货单仅支持 XLSX 文件')
        name, _, digest = files.inspect_upload(content)
        if digest in digests or name in names: raise ValidationError('同一批次包含重复到货单')
        digests.add(digest); names.add(name)
        try:
            prepared.append((content, digest, read_workbook(content)))
        except ValidationError as exc:
            errors.append(f'{name}：{"；".join(exc.messages)}')
    if errors:
        raise ValidationError(errors)
    # File storage has its own durable audit. Posting below is one transaction,
    # including every stock delta and ledger row; failed posting leaves only the
    # uploaded source file in the private file center, never partial inventory.
    staged = []
    source_repo = Repository(ctx.project, ctx.user, 'DataSourceFile')
    for content, digest, sheets in prepared:
        if ArrivalImport.objects.filter(project=ctx.project, active_digest=digest).exists(): raise ValidationError('该到货文件已导入，请勿重复入库')
        content.seek(0)
        item = files.upload(ctx, content, table_id=source_repo.table.pk)
        staged.append((item, digest, sheets))
    posted = []
    with transaction.atomic(), prepared_business_writes(ctx):
        lock_resources(ctx)
        for item, digest, sheets in staged:
            if ArrivalImport.objects.filter(project=ctx.project, active_digest=digest).exists() or ArrivalImport.objects.filter(project=ctx.project, withdrawn_at__isnull=True, file__name=item['name']).exists():
                raise ValidationError('该到货文件或同名到货单已入库，请先撤销原单据')
            receipt = ArrivalImport.objects.create(project=ctx.project, file_id=item['id'], source_key=f'arrival:{uuid4().hex}',
                digest=digest, active_digest=digest, actor=ctx.user)
            source_row = source_repo.save({'record_key': receipt.source_key, 'source_type': 'arrival', 'source_key': receipt.source_key,
                              'display_name': item['name'], 'relative_path': f'erp://files/{item["id"]}', 'file_size': item['size'],
                              'file_updated_at': receipt.created_at.timestamp(), 'sheet_names': [rows[0]['sheet_name'] for _, rows in sheets if rows]},
                             schema_revision=source_repo.table.revision, source='pipecloud.arrival')
            files.link(ctx, receipt.file_id, source_row.pk, source_repo.binding['fields']['relative_path'])
            materials = []
            for role, rows in sheets:
                repo = Repository(ctx.project, ctx.user, role)
                pending = ({'values': dict(values, record_key=f'arrival:{uuid4().hex}', source_file=receipt.source_key)} for values in rows)
                for _ in repo.save_batches(pending, schema_revision=repo.table.revision, source='pipecloud.arrival'): pass
                if role == 'ArrivalMaterialRow': materials.extend(rows)
            post_inventory(ctx, receipt, materials)
            posted.append(file_payload(receipt))
    return {'file': posted[-1], 'files': posted, 'libraryUpdate': {'ok': True, 'stdout': '到货单与库存已同步，已记录库存流水'}}


def file_payload(receipt):
    versions = getattr(receipt.file, '_arrival_original_versions', None)
    if versions is None:
        version = receipt.file.versions.get(number=1)
    else:
        if not versions: raise receipt.file.versions.model.DoesNotExist()
        version = versions[0]
    return {'receiptId': receipt.pk, 'name': receipt.file.name, 'path': f'erp://files/{receipt.file_id}',
            'updatedAt': receipt.created_at, 'size': version.size,
            'withdrawn': bool(receipt.withdrawn_at)}


@transaction.atomic
@prepared_operation
def withdraw(ctx, receipt_id):
    authorize(ctx)
    lock_resources(ctx)
    receipt = ArrivalImport.objects.select_for_update().get(pk=receipt_id, project=ctx.project)
    if receipt.withdrawn_at: raise ValidationError('到货单已经撤销，不能重复撤销')
    ledger = Repository(ctx.project, ctx.user, 'MaterialStockMovement')
    movements = [row['values'] for row in ledger.rows(limit=50001) if row['values'].get('receipt_key') == str(receipt.pk) and row['values'].get('movement_type') == 'arrival']
    if not movements: raise ValidationError('缺少入库流水，不能撤销')
    targets = {}
    for entry in movements:
        role = 'PipeMaterialRow' if entry.get('pipe_row') else 'FittingMaterialRow'
        identity = entry.get('pipe_row') or entry.get('fitting_row')
        key = (role, identity)
        targets[key] = targets.get(key, Decimal(0)) + decimal(entry['quantity_delta'])
    for (role, identity), quantity in targets.items():
        repo = Repository(ctx.project, ctx.user, role)
        old = next((row for row in repo.rows(limit=50001) if row['values']['record_key'] == identity), None)
        if not old: raise ValidationError('原入库材料已不存在，不能撤销')
        values = old['values']
        if any(decimal(values.get(key)) != 0 for key in ('locked_qty', 'coated_locked_qty', 'uncoated_locked_qty', 'used_qty')):
            raise ValidationError('到货材料已被占用或使用，请先释放占用或处理相关计划')
        if role == 'PipeMaterialRow' and any(values.get(key) for key in ('cut_lengths', 'loss_lengths', 'consumed_lengths')):
            raise ValidationError('管子已有切割或材料占用记录，不能撤销入库')
        stock = decimal(values.get('stock_qty'))
        if stock < quantity: raise ValidationError('库存数量不足以撤销该到货单')
        changed = {'stock_qty': str(stock - quantity)}
        if role == 'PipeMaterialRow':
            if decimal(values.get('remaining_length')) != stock:
                raise ValidationError('管子剩余长度已变化，不能撤销入库')
            changed['remaining_length'] = str(stock - quantity)
        if decimal(values.get('anti_corrosion_stock_qty')) > 0:
            changed['anti_corrosion_stock_qty'] = str(max(Decimal(0), decimal(values['anti_corrosion_stock_qty']) - quantity))
        row = repo.save(changed, row_id=old['id'], revision=old['revision'], schema_revision=repo.table.revision, source='pipecloud.inventory')
        movement(ctx, receipt, repo, row, -quantity, 'arrival_withdrawal')
    receipt.withdrawn_at = timezone.now(); receipt.withdrawn_by = ctx.user; receipt.active_digest = None
    receipt.save(update_fields=['withdrawn_at', 'withdrawn_by', 'active_digest'])
    return {'ok': True, 'receiptId': receipt.pk, 'message': '到货单已撤销，原文件与库存流水保留，可重新导入修正后的到货单'}
