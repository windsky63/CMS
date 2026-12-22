"""Shared native field definitions and canonical values, independent of plugins."""
import json
from datetime import datetime, timezone
from decimal import Decimal

NUMERIC = {'number','integer','money'}
STRUCTURED = {'json','attachment'}
TYPES = {'text','number','date','boolean','integer','money','datetime','enum','json','attachment','member','dictionary'}


def normalize(field,value):
    kind=field['type']
    if kind=='member':
        if isinstance(value,bool) or not isinstance(value,(int,str)) or not str(value).isdigit() or not 1<=int(value)<2**63:raise ValueError()
        return int(value)
    if kind=='dictionary':
        if not isinstance(value,str) or not 1<=len(value)<=64:raise ValueError()
        return value
    if kind=='integer':
        if isinstance(value,bool):raise ValueError()
        number=Decimal(str(value))
        if not number.is_finite() or number!=number.to_integral_value() or not -(2**63)<=number<2**63:raise ValueError()
        return str(int(number))  # Preserve all signed 64-bit digits in browsers.
    if kind=='money':
        if isinstance(value,bool):raise ValueError()
        number=Decimal(str(value))
        if not number.is_finite() or abs(number)>=Decimal('1e18') or number!=number.quantize(Decimal('.01')):raise ValueError()
        if not number:number=Decimal(0)
        return format(number.quantize(Decimal('.01')),'f')
    if kind=='datetime':
        parsed=datetime.fromisoformat(str(value).replace('Z','+00:00'))
        if parsed.tzinfo is None:raise ValueError('日期时间须包含时区')
        return parsed.astimezone(timezone.utc).isoformat(timespec='microseconds')
    if kind=='enum':
        if not isinstance(value,str) or value not in field['options']:raise ValueError()
        return value
    if kind=='attachment':
        if not isinstance(value,list) or len(value)>20 or any(type(item)is not int or item<1 for item in value) or len(set(value))!=len(value) or field['required'] and not value:raise ValueError()
        return value
    if kind=='json':
        if len(json.dumps(value,ensure_ascii=False,allow_nan=False).encode())>65536:raise ValueError()
        return value
    raise ValueError('未知字段类型')
