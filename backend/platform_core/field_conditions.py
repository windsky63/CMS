from decimal import Decimal
from .record_rules import COMPARISONS
from .field_types import NUMERIC
from pipecloud.services.business_tables import normalize, TableError


def configure(fields, raw):
    known = {field['key']:field for field in fields}
    for field, item in zip(fields, raw):
        for key in ('visible_if','required_if'):
            if key not in item:
                continue
            if field['required'] or any(field.get(k) for k in ('serial','lookup','reference','control')) or field['type'] in ('member','attachment','json','dictionary'):
                raise TableError('条件仅适用于可选的普通输入字段')
            rule = item[key]
            if (not isinstance(rule,dict) or set(rule) != {'field','op','value'}
                    or not isinstance(rule['field'],str) or rule['op'] not in (*COMPARISONS,'empty','filled')):
                raise TableError('字段条件无效')
            source = known.get(rule['field'])
            if (not source or source == field or source['type'] not in ('text','boolean','enum','date',*NUMERIC)
                    or any(source.get(k) for k in ('serial','lookup','reference','control'))):
                raise TableError('请选择其他普通文本、日期、数值、是非或枚举字段作为条件来源')
            if rule['op'] in ('gt','gte','lt','lte') and source['type'] not in (*NUMERIC,'date'):
                raise TableError('大小比较需要数值或日期字段')
            value = normalize(dict(source,required=True),rule['value']) if rule['op'] in COMPARISONS else None
            field[key] = {**rule,'value':value}
    for field in fields:
        for key in ('visible_if','required_if'):
            if field.get(key) and known[field[key]['field']].get('visible_if'):
                raise TableError('条件来源须始终可见，不能循环依赖')


def matches(rule, values, types):
    value = values.get(rule['field'])
    op = rule['op']
    if op == 'empty':return value is None
    if op == 'filled':return value is not None
    if value is None:return op=='ne'
    target = rule['value']
    if types[rule['field']] in NUMERIC:
        value,target = Decimal(str(value)),Decimal(str(target))
    return COMPARISONS[op](value,target)


def validate(fields, values):
    types = {f['key']:f['type'] for f in fields}
    for field in fields:
        if (field.get('required_if') and values.get(field['key']) is None
                and (not field.get('visible_if') or matches(field['visible_if'],values,types))
                and matches(field['required_if'],values,types)):
            raise TableError(f'{field["label"]}在当前条件下为必填项')
