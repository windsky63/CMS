from decimal import Decimal, InvalidOperation
import re

from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from pipecloud.services.business_tables import TableError


def number(value, label):
    try:
        if len(str(value)) <= 100:
            result = Decimal(str(value))
            if result.is_finite() and -30 <= result.as_tuple().exponent <= 30:
                return result
    except InvalidOperation:
        pass
    raise TableError(f'{label}范围设置无效')


def configure(field, raw):
    limits = raw.get('limits')
    if limits is None:
        return
    label = field['label']
    text = field['type']=='text'
    if (field['type'] not in ('text','number','money','integer') or field.get('serial')
            or not isinstance(limits,dict) or limits.keys()-{'min','max','format','suffix','digits','percent','alert'}):
        raise TableError(f'{label}不支持该约束')
    clean = {}
    for key,value in limits.items():
        if value is None or value=='':
            continue
        if key in ('min','max','alert'):
            bound = number(value,label)
            if text and (key=='alert' or not 0<=bound<=10000 or bound!=int(bound)):
                raise TableError(f'{label}长度须为 0 至 10000 的整数')
            clean[key] = int(bound) if text else str(bound)
        elif key=='format' and text and value in ('email','phone','code'):
            clean[key]=value
        elif not text and (key=='digits' and type(value) is int and 0<=value<=12
                           or key=='suffix' and isinstance(value,str) and len(value)<=16
                           or key=='percent' and type(value) is bool):
            clean[key]=value
        else:
            raise TableError(f'{label}格式设置无效')
    if 'min' in clean and 'max' in clean and Decimal(clean['min'])>Decimal(clean['max']):
        raise TableError(f'{label}下限不能超过上限')
    if clean:
        field['limits']=clean


def check(field, value):
    limits = field.get('limits')
    if not limits or value is None:
        return
    label = field['label']
    text = field['type']=='text'
    amount = len(value) if text else Decimal(str(value))
    for key,description in [('min','不得低于'),('max','不得超过')]:
        if key in limits and (amount < Decimal(limits[key]) if key=='min' else amount > Decimal(limits[key])):
            unit = '长度' if text else ''
            raise TableError(f'{label}{unit}{description}{limits[key]}')
    fmt = limits.get('format')
    if fmt=='email':
        try:
            validate_email(value)
        except ValidationError as exc:
            raise TableError(f'{label}邮箱格式无效') from exc
    if fmt=='phone' and not re.fullmatch(r'1[3-9][0-9]{9}',value):
        raise TableError(f'{label}手机号格式无效')
    if fmt=='code' and not re.fullmatch(r'[A-Za-z0-9_-]+',value):
        raise TableError(f'{label}只允许字母、数字、下划线和短横线')
