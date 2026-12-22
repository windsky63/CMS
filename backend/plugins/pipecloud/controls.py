from datetime import datetime
from decimal import Decimal
import json


def json_value(value):
    try:
        parsed = json.loads(value, parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)))
        return json.dumps(parsed, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError('请输入有效的 JSON 数据') from exc


def datetime_value(value):
    try:
        return datetime.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValueError('请输入 ISO 日期时间，例如 2026-12-17T09:00:00+08:00') from exc


def integer_value(value):
    number = Decimal(str(value))
    if number != number.to_integral_value():
        raise ValueError('此字段只接受整数')
    return str(int(number))


def positive_integer_value(value):
    result = integer_value(value)
    if int(result) < 0:
        raise ValueError('此字段只接受非负整数')
    return result
