"""Copied original pipe allocation rendering; data is read from CMS forms."""
import json
import math
import pandas as pd
from django.core.exceptions import ValidationError
from . import form_frames

def _number_value(value, default=0.0):
    number = pd.to_numeric(value, errors='coerce')
    if pd.isna(number): return default
    if not math.isfinite(float(number)): raise ValidationError('管子库存包含非有限长度，请检查原始数据')
    return float(number)

CUTTING_COLUMNS = {
    'material_code': '材料代码',
    'description': '名称及规格',
    'pipe_no': '管子序号',
    'stock_qty': '库存数量（米）',
    'original_length': '原始米数',
    'remaining_length': '剩余米数',
    'cut_lengths': '已切割长度列表',
    'loss_lengths': '切割损耗列表',
    'consumed_lengths': '实际占用长度列表',
    'heat_no': '炉批号',
}

def _parse_number_list(value):
    if isinstance(value, list):
        return [_number_value(item) for item in value if pd.notna(item)]

    if pd.isna(value) or str(value).strip() == '':
        return []

    text = str(value).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [_number_value(item) for item in parsed if pd.notna(item)]
    except json.JSONDecodeError:
        pass

    numbers = []
    for part in text.replace('，', ',').replace(';', ',').replace('；', ',').split(','):
        part = part.strip()
        if part:
            numbers.append(_number_value(part))
    return numbers

def _text_value(row, column_name):
    if column_name not in row.index:
        return ''
    value = row.get(column_name)
    return '' if pd.isna(value) else str(value).strip()

def _cutting_pipe_payload(row):
    original_length = _number_value(row.get(CUTTING_COLUMNS['original_length']))
    if original_length <= 0:
        original_length = _number_value(row.get(CUTTING_COLUMNS['stock_qty']))
    remaining_length = _number_value(row.get(CUTTING_COLUMNS['remaining_length']))
    cut_lengths = _parse_number_list(row.get(CUTTING_COLUMNS['cut_lengths']))
    loss_lengths = _parse_number_list(row.get(CUTTING_COLUMNS['loss_lengths']))
    consumed_lengths = _parse_number_list(row.get(CUTTING_COLUMNS['consumed_lengths']))

    if len(consumed_lengths) != len(cut_lengths):
        consumed_lengths = [
            round(cut + (loss_lengths[index] if index < len(loss_lengths) else 0), 3)
            for index, cut in enumerate(cut_lengths)
        ]

    used_length = round(sum(consumed_lengths), 3)
    if remaining_length <= 0 and original_length > used_length:
        remaining_length = round(original_length - used_length, 3)

    segments = []
    cursor = 0.0
    for index, cut_length in enumerate(cut_lengths):
        consumed_length = consumed_lengths[index] if index < len(consumed_lengths) else cut_length
        loss_length = loss_lengths[index] if index < len(loss_lengths) else max(consumed_length - cut_length, 0)
        segment_length = max(float(consumed_length), 0)
        if segment_length <= 0:
            continue
        segments.append({
            'type': 'cut',
            'index': index + 1,
            'label': round(float(cut_length), 3),
            'length': round(float(cut_length), 3),
            'consumedLength': round(segment_length, 3),
            'lossLength': round(float(loss_length), 3),
            'start': round(cursor, 3),
            'percent': round(segment_length / original_length * 100, 4) if original_length > 0 else 0,
        })
        cursor = round(cursor + segment_length, 3)

    if remaining_length > 0:
        segments.append({
            'type': 'remaining',
            'index': None,
            'label': round(remaining_length, 3),
            'length': round(remaining_length, 3),
            'consumedLength': round(remaining_length, 3),
            'lossLength': 0,
            'start': round(cursor, 3),
            'percent': round(remaining_length / original_length * 100, 4) if original_length > 0 else 0,
        })

    return {
        'pipeNo': _text_value(row, CUTTING_COLUMNS['pipe_no']),
        'inventoryType': _text_value(row, '库存类型'),
        'materialCode': _text_value(row, CUTTING_COLUMNS['material_code']),
        'description': _text_value(row, CUTTING_COLUMNS['description']),
        'heatNo': _text_value(row, CUTTING_COLUMNS['heat_no']),
        'originalLength': round(original_length, 3),
        'usedLength': used_length,
        'remainingLength': round(max(remaining_length, 0), 3),
        'utilization': round(used_length / original_length * 100, 1) if original_length > 0 else 0,
        'cutCount': len(cut_lengths),
        'segments': segments,
    }


def query(ctx, anti_only=False):
    rows = []
    with form_frames.session(ctx):
        for key, inventory_type in (('pipe-library', '普通'), ('anti-pipe-library', '防腐')):
            if anti_only and key != 'anti-pipe-library': continue
            frame = form_frames._model_dataframe('PipeMaterialRow', ctx.project, source_file__source_key=key)
            frame['库存类型'] = inventory_type
            rows.extend(_cutting_pipe_payload(row) for _, row in frame.iterrows())
    rows = [row for row in rows if row['originalLength'] > 0 and row['cutCount'] > 0]
    rows.sort(key=lambda row: (row['materialCode'], row['pipeNo']))
    total = round(sum(row['originalLength'] for row in rows), 3)
    used = round(sum(row['usedLength'] for row in rows), 3)
    return {'path': f'erp://apps/{ctx.project.pk}/pipes', 'source': 'cutting', 'rows': rows, 'total': len(rows),
            'totalOriginalLength': total, 'totalUsedLength': used,
            'totalRemainingLength': round(sum(row['remainingLength'] for row in rows), 3),
            'averageUtilization': round(used / total * 100, 1) if total else 0}
