"""Plan patch previews never persist; saving still uses the versioned execution service."""
from io import BytesIO
import json

from django.core.exceptions import ValidationError
from django.http import FileResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from platform_core.imports import open_workbook
from platform_core.boolean_upgrade import boolean_value
from . import plan_queries
from .plan_execution import PRIMARY_FILES, STATUS_FIELDS, number
from .services import role_spec


def import_patch(ctx, key, params, form, uploaded):
    _, plan, repo, records, payload = plan_queries.resolve_file(ctx, key, params, form.get('sheet'))
    if payload['name'] != PRIMARY_FILES[key] or plan_queries.date_text(plan['values']['plan_date']) != timezone.localdate().strftime('%Y%m%d'):
        raise ValidationError('仅支持向今日工序主单导入完成情况')
    if form.get('version') != payload['version']:
        raise ValidationError('工作表已变化，请刷新后重新导入补丁')
    if uploaded is None:
        raise ValidationError('请选择 Excel 补丁文件')
    field = 'completed_area' if key == 'anti-corrosion' else STATUS_FIELDS[key]
    label = next(item['label'] for item in role_spec(repo.role)['fields'] if item['key'] == field)
    # Material orders can span several welds: patches use the stable row identity, never row positions.
    identity = '记录标识' if key == 'anti-corrosion' else '库序号'
    book = open_workbook(uploaded, data_only=True)
    try:
        sheet = book[form['sheet']] if form.get('sheet') in book.sheetnames else book.active
        if sheet.max_row > 50001 or sheet.max_column > 300:
            raise ValidationError('补丁超过行列限制')
        iterator = sheet.iter_rows(values_only=True)
        headers = [str(item).strip() if item is not None else '' for item in next(iterator, [])]
        if len([item for item in headers if item]) != len(set(item for item in headers if item)) or identity not in headers or label not in headers:
            raise ValidationError(f'补丁须包含唯一的“{identity}”及“{label}”列')
        valid = {str(row.get(identity) or '').strip() for row in payload['rows']}
        rows, seen = [], set()
        for cells in iterator:
            if all(value is None for value in cells):
                continue
            raw = dict(zip(headers, cells))
            record_key = str(raw.get(identity) or '').strip()
            if not record_key or record_key in seen or record_key not in valid:
                raise ValidationError('补丁标识重复、为空或不属于当前计划工作表')
            seen.add(record_key)
            value = str(number(raw.get(label))) if key == 'anti-corrosion' else boolean_value(raw.get(label))
            rows.append({identity: record_key, label: value})
        return {'columns': [identity, label], 'rows': rows, 'sheet': payload['sheet'], 'total': len(rows), 'saved': False}
    finally:
        book.close()


def export_patch(ctx, key, params, body):
    if not isinstance(body, dict):
        raise ValidationError('导出参数无效')
    _, _, _, _, payload = plan_queries.resolve_file(ctx, key, params, body.get('sheet'))
    if body.get('version') != payload['version']:
        raise ValidationError('工作表已变化，请刷新后重新导出')
    incoming = body.get('rows')
    if not isinstance(incoming, list) or len(incoming) != len(payload['rows']):
        raise ValidationError('导出行数与工作表不一致')
    editable = {'cutting': '材料下料状态', 'welding': '材料焊接状态', 'anti-corrosion': '已完成面积'}[key]
    for old, new in zip(payload['rows'], incoming):
        if not isinstance(new, dict) or set(new) != set(old) or any(old[column] != new[column] for column in old if column != editable):
            raise ValidationError('导出包含不属于当前计划的字段或行')
    columns = body.get('columns')
    if not isinstance(columns, list) or len(columns) != len(payload['columns']) or set(columns) != set(payload['columns']):
        raise ValidationError('导出列与当前工作表不一致')
    book = Workbook(write_only=True); sheet = book.create_sheet(payload['sheet'][:31])
    try:
        for values in [columns, *[[row.get(column) for column in columns] for row in incoming]]:
            cells = []
            for value in values:
                value = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
                if value is not None and len(str(value)) > 32767:
                    raise ValidationError('导出字段超过 Excel 单元格限制')
                cell = WriteOnlyCell(sheet, value=value)
                if isinstance(value, str):
                    cell.data_type = 's'
                cells.append(cell)
            sheet.append(cells)
        output = BytesIO(); book.save(output); output.seek(0)
    finally:
        book.close()
    return FileResponse(output, as_attachment=True, filename='plan-patch.xlsx')
