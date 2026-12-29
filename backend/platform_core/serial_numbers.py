from django.utils import timezone
from pipecloud.models import BusinessTableRow
from pipecloud.services.business_tables import TableError
from .models import FormSerialCounter


LENGTH = {'none': 0, 'year': 4, 'month': 6, 'day': 8}
DEFAULTS = dict(prefix='', date='none', reset='none', source='', separator='-', digits=4, start=1, step=1)


def configure(field, raw, table):
    if field['type'] != 'text' or any(raw.get(k) for k in ('control', 'reference', 'lookup')):
        raise TableError('流水号必须是独立的文本字段')
    config = raw['serial']
    if not isinstance(config, dict) or set(config) - DEFAULTS.keys():
        raise TableError('流水号规则无效')
    rule = {**DEFAULTS, **config}
    for key, limit in [('prefix', 64), ('separator', 8), ('source', 64)]:
        if not isinstance(rule[key], str) or len(rule[key]) > limit:
            raise TableError('流水号前缀、分隔符或来源字段无效')
        rule[key] = rule[key].strip()
    for key, limit in [('digits', 8), ('start', 99999999), ('step', 99999999)]:
        if type(rule[key]) is not int or not 1 <= rule[key] <= limit:
            raise TableError('流水号位数须为 1 至 8，起始值与步长须为 1 至 99999999 的整数')
    if any(not isinstance(rule[k], str) or rule[k] not in LENGTH for k in ('date', 'reset')) or LENGTH[rule['reset']] > LENGTH[rule['date']]:
        raise TableError('流水号重置周期不能短于日期显示周期')
    old = next((f for f in table.fields if f['key'] == field['key']), None) if table else None
    if old and old.get('serial') and old['serial']['reset'] != rule['reset']:
        raise TableError('已保存的流水号不能更换重置周期')
    # Existing rows stay unnumbered. Every new row still receives a unique value.
    required = old['required'] if old and old.get('serial') else not (table and BusinessTableRow.all_objects.filter(table=table).exists())
    field.update(serial=rule, required=required, unique=True)


def validate_sources(fields):
    serials = [f for f in fields if f.get('serial')]
    if len(serials) > 1:
        raise TableError('每张表只能设置一个流水号')
    if serials:
        source = serials[0]['serial']['source']
        if source and not any(f['key'] == source and not f.get('serial') and
                              f['type'] in ('text', 'enum', 'integer', 'number', 'money') for f in fields):
            raise TableError('请选择有效的文本、枚举或数值字段作为流水号来源')


def assign(table, field, raw, values, row):
    key, rule = field['key'], field['serial']
    previous = row.values.get(key) if row else None
    if raw.get(key) not in (None, '', previous):
        raise TableError('流水号由系统生成，不能手动填写或修改')
    if row:
        values[key] = previous
        return
    today = timezone.localdate().strftime('%Y%m%d')
    period = today[:LENGTH[rule['reset']]]
    counter, created = FormSerialCounter.objects.select_for_update().get_or_create(
        table=table, period=period, defaults={'last_value': rule['start']})
    if not created:
        counter.last_value += rule['step']
        if counter.last_value > 2**63 - 1:
            raise TableError('流水号已超出可用范围')
        counter.save(update_fields=['last_value'])
    source = values.get(rule['source'])
    parts = [rule['prefix'], today[:LENGTH[rule['date']]], '' if source is None else str(source),
             str(counter.last_value).zfill(rule['digits'])]
    values[key] = rule['separator'].join(part for part in parts if part)
