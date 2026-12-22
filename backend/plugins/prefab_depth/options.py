"""Bounded calculation settings; construction rules remain in the source engine."""
import json
import math
from pathlib import Path
import re

POLICY_FIELDS = {
    'plane_check_enabled': (bool, None, None),
    'plane_tolerance_mm': (float, .001, 100),
    'transport_max_mm': (float, 100, 12000),
    'transport_second_mm': (float, 100, 2500),
    'folded_length_max_m': (float, .1, 15),
    'slope_coordinate_tolerance_mm': (float, 0, 100),
    'external_table_coordinate_tolerance_mm': (float, .001, 10),
    'source_length_margin_ratio': (float, 0, 1),
}


def validate(options):
    if not isinstance(options, dict) or set(options) - {'line_attribute', 'stock_cs_m', 'stock_ss_m', 'external_sheet', 'policy'}:
        raise ValueError('不支持的计算参数')
    result = {'line_attribute': 'ATTRIBUTE136', 'stock_cs_m': 12., 'stock_ss_m': 6., 'external_sheet': 0, 'policy': {}}
    result.update(options)
    if not isinstance(result['line_attribute'], str) or not re.fullmatch(r'[A-Z][A-Z0-9_-]{0,63}', result['line_attribute']):
        raise ValueError('管线号字段须为大写 PCF 属性名')
    for key in ('stock_cs_m', 'stock_ss_m'):
        value = result[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not .1 <= value <= 100:
            raise ValueError('分料长度须为 0.1 至 100 米')
    sheet = result['external_sheet']
    if not ((type(sheet) is int and 0 <= sheet <= 100) or (isinstance(sheet, str) and 1 <= len(sheet) <= 31)):
        raise ValueError('外部表工作表须为名称或从 0 开始的序号')
    policy = result['policy']
    if not isinstance(policy, dict) or set(policy) - POLICY_FIELDS.keys():
        raise ValueError('不支持的策略参数')
    for key, value in policy.items():
        kind, low, high = POLICY_FIELDS[key]
        if kind is bool:
            if type(value) is not bool:
                raise ValueError('共面检查开关须为布尔值')
        elif type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{key} 超出允许范围 {low} 至 {high}')
    return result


def defaults():
    return {'options': validate({}), 'policy': json.loads(Path(__file__).with_name('policy.json').read_text(encoding='utf-8')),
            'policy_fields': {key: {'type': 'boolean' if value[0] is bool else 'number', 'min': value[1], 'max': value[2]}
                              for key, value in POLICY_FIELDS.items()}}
