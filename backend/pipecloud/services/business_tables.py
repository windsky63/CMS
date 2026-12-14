import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction, models as django_models
from django.db.models import Count
from pipecloud import models

from . import business_table_storage as storage

TYPES = {'text', 'number', 'date', 'boolean'}


class TableError(ValueError):
    pass


def builtin_tables(project):
    """Extension point for future ERP modules; no industry tables are bundled."""
    return {}


def custom_key(table):
    return f'custom:{table.pk}'


def describe(table):
    return {'id': table.pk, 'key': custom_key(table), 'name': table.name, 'fields': table.fields,
            'revision': table.revision, 'rowCount': table.row_count if hasattr(table, 'row_count') else table.rows.count()}


def target_descriptor(project, key):
    if key.startswith('custom:'):
        try:
            table = models.BusinessTable.objects.get(project=project, pk=int(key.split(':')[1]))
        except (ValueError, models.BusinessTable.DoesNotExist):
            raise TableError('关联目标表不存在或不属于当前项目')
        if table.schema_busy:
            raise TableError('目标表结构正在更新，请稍后重试')
        if key != custom_key(table):
            raise TableError('关联目标表标识无效')
        return {'key': key, 'name': table.name, 'fields': table.fields, 'table': table}
    spec = builtin_tables(project).get(key)
    if not spec:
        raise TableError('关联目标表不存在')
    name, query, lookup, model = spec
    field = lookup.split('__')[-1]
    label = '库序号' if field == 'library_seq' else str(model._meta.get_field(field).verbose_name)
    return {'key': key, 'name': name, 'fields': [{'key': field, 'label': label, 'type': 'text', 'unique': True, 'required': True}], 'query': query, 'lookup': lookup, 'model': model}


def catalog(project):
    builtins = []
    for key in builtin_tables(project):
        item = target_descriptor(project, key)
        builtins.append({key: item[key] for key in ('key', 'name', 'fields')})
    custom = [describe(table) for table in models.BusinessTable.objects.filter(project=project).annotate(row_count=Count('rows')).order_by('id')]
    return {'tables': custom, 'targets': [*builtins, *custom]}


def validate_fields(project, fields, table=None):
    if not isinstance(fields, list) or not 1 <= len(fields) <= 80:
        raise TableError('请定义 1 至 80 个字段')
    result, keys, labels = [], set(), set()
    for raw in fields:
        if not isinstance(raw, dict):
            raise TableError('字段定义无效')
        key, label, kind = raw.get('key', ''), str(raw.get('label') or '').strip(), raw.get('type', 'text')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', key) or key in keys or '__' in key or key in {*dir(django_models.Model), 'id', 'pk', 'objects'}:
            raise TableError('字段标识须以小写字母开头，且不能重复')
        if not label or len(label) > 120 or label in labels or kind not in TYPES:
            raise TableError('字段名称或类型无效，字段名称不能重复')
        field = {'key': key, 'label': label, 'type': kind, 'required': bool(raw.get('required')), 'unique': bool(raw.get('unique'))}
        reference = raw.get('reference')
        if reference:
            if not isinstance(reference, dict) or not isinstance(reference.get('table'), str):
                raise TableError('关联配置无效')
            if table and reference['table'] == custom_key(table):
                raise TableError('请选择另一张表进行关联')
            target = target_descriptor(project, reference['table'])
            target_field = next((f for f in target['fields'] if f['key'] == reference.get('field') and f['unique']), None)
            if not target_field:
                raise TableError('关联必须指向目标表的唯一键')
            if target_field['type'] != kind:
                raise TableError(f'{label}的类型与目标键类型不一致')
            field['reference'] = {'table': reference['table'], 'field': target_field['key']}
        keys.add(key); labels.add(label); result.append(field)
    if not any(f['unique'] and f['required'] for f in result):
        raise TableError('每张表至少需要一个必填的唯一键')
    return result


def save_definition(project, payload, table_id=None):
    old = models.BusinessTable.objects.filter(project=project, pk=table_id).values('name', 'fields', 'revision').first() if table_id else None
    table = _save_definition(project, payload, table_id)
    try:
        storage.sync_structure(table, old['fields'] if old else None)
    except Exception:
        if old:
            models.BusinessTable.objects.filter(pk=table.pk).update(**old, schema_busy=False)
        else:
            models.BusinessTable.objects.filter(pk=table.pk).delete()
        raise
    models.BusinessTable.objects.filter(pk=table.pk).update(schema_busy=False)
    table.schema_busy = False
    return table


@transaction.atomic
def _save_definition(project, payload, table_id=None):
    models.Project.objects.select_for_update().get(pk=project.pk)
    table = models.BusinessTable.objects.filter(project=project, pk=table_id).first() if table_id else None
    if table_id and not table:
        raise TableError('表不存在')
    if table and table.schema_busy:
        raise TableError('表结构正在更新，请稍后重试')
    if table and payload.get('revision') != table.revision:
        raise TableError('表结构已更新，请刷新后重试')
    name = str(payload.get('name') or '').strip()
    if not name or len(name) > 120:
        raise TableError('请填写有效表名')
    if models.BusinessTable.objects.filter(project=project, name=name).exclude(pk=table_id).exists():
        raise TableError('当前项目中已有同名表')
    fields = validate_fields(project, payload.get('fields'), table)
    by_key = {f['key']: f for f in fields}
    if table:
        if table.rows.exists():
            for old in table.fields:
                new = by_key.get(old['key'])
                if not new or any(new.get(k) != old.get(k) for k in ('type', 'required', 'unique', 'reference')):
                    raise TableError('已有数据的字段只能修改显示名称；可新增非必填字段')
            old_keys = {f['key'] for f in table.fields}
            if any(f['required'] for f in fields if f['key'] not in old_keys):
                raise TableError('已有数据的表只能新增非必填字段')
        for other in models.BusinessTable.objects.filter(project=project).exclude(pk=table.pk):
            for field in other.fields:
                ref = field.get('reference') or {}
                if ref.get('table') == custom_key(table):
                    target = by_key.get(ref['field'])
                    if not target or not target['unique'] or target['type'] != field['type']:
                        raise TableError(f'键被“{other.name}”使用，不能删除或修改其类型')
        table.name, table.fields, table.revision = name, fields, table.revision + 1
        table.schema_busy = True
        table.save()
    else:
        table = models.BusinessTable.objects.create(project=project, name=name, fields=fields, schema_busy=True)
    return table


def normalize(field, value):
    if value is None or value == '':
        if field['required']:
            raise TableError(f'{field["label"]}为必填项')
        return None
    try:
        if field['type'] == 'boolean':
            if type(value) is not bool:
                raise ValueError()
            return value
        if field['type'] == 'number':
            if isinstance(value, bool):
                raise ValueError()
            number = Decimal(str(value))
            if not number.is_finite() or len(str(value)) > 100:
                raise ValueError()
            if number.adjusted() > 25 or number.as_tuple().exponent < -12 or number.as_tuple().exponent > 25:
                raise ValueError()
            text = format(number, 'f')
            return (text.rstrip('0').rstrip('.') if '.' in text else text) if number else '0'
        if field['type'] == 'date':
            return date.fromisoformat(str(value)).isoformat()
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise ValueError()
        text = str(value).strip()
        if not text and field['required']:
            raise ValueError()
        if len(text) > 10000:
            raise ValueError()
        return text or None
    except (ValueError, InvalidOperation, OverflowError):
        raise TableError(f'{field["label"]}的值不符合字段类型')


def key_value(value):
    return str(value).lower() if type(value) is bool else str(value)


def resolve_reference(project, reference, value):
    target = target_descriptor(project, reference['table'])
    if 'table' in target:
        record = models.BusinessTableKey.objects.filter(table=target['table'], field=reference['field'], value=key_value(value)).select_related('row').first()
        if not record:
            raise TableError(f'“{target["name"]}”中找不到关联键 {value}')
        return target, record.row
    query = target['query'].filter(**{target['lookup']: value})
    records = list(query[:2])
    if len(records) != 1:
        raise TableError(f'“{target["name"]}”中关联键 {value}不存在或不唯一')
    return target, records[0]


@transaction.atomic
def save_row(project, table_id, payload, row_id=None):
    models.Project.objects.select_for_update().get(pk=project.pk)
    table = models.BusinessTable.objects.get(project=project, pk=table_id)
    if table.schema_busy:
        raise TableError('表结构正在更新，请稍后重试')
    if payload.get('schemaRevision') != table.revision:
        raise TableError('表结构已更新，请刷新后填写')
    row = models.BusinessTableRow.objects.filter(table=table, pk=row_id).first() if row_id else None
    if row_id and not row:
        raise TableError('记录不存在')
    if row and payload.get('revision') != row.revision:
        raise TableError('记录已被修改，请刷新后重试')
    raw = payload.get('values')
    if not isinstance(raw, dict) or set(raw) - {f['key'] for f in table.fields}:
        raise TableError('记录字段无效')
    values = {f['key']: normalize(f, raw.get(f['key'])) for f in table.fields}
    if row:
        for link in row.incoming_links.select_related('source__table'):
            field = next(f for f in link.source.table.fields if f['key'] == link.field)
            target_key = field['reference']['field']
            if row.values.get(target_key) != values.get(target_key):
                raise TableError('该键已被其他记录关联，不能修改')
    for field in table.fields:
        value = values[field['key']]
        if field['unique'] and value is not None:
            text = key_value(value)
            if len(text) > 255:
                raise TableError('唯一键最多为 255 个字符')
            if models.BusinessTableKey.objects.filter(table=table, field=field['key'], value=text).exclude(row=row).exists():
                raise TableError(f'{field["label"]}不能重复')
    links = []
    for field in table.fields:
        if field.get('reference') and values[field['key']] is not None:
            target, target_row = resolve_reference(project, field['reference'], values[field['key']])
            if 'table' in target:
                links.append((field['key'], target_row))
    if row:
        row.values, row.revision = values, row.revision + 1
        row.save()
        row.keys.all().delete(); row.links.all().delete()
    else:
        row = models.BusinessTableRow.objects.create(table=table, values=values)
    models.BusinessTableKey.objects.bulk_create([models.BusinessTableKey(table=table, row=row, field=f['key'], value=key_value(values[f['key']])) for f in table.fields if f['unique'] and values[f['key']] is not None])
    models.BusinessTableLink.objects.bulk_create([models.BusinessTableLink(source=row, field=key, target=target) for key, target in links])
    storage.write_row(table, row)
    return row


def record_payload(row):
    return {'id': row.pk, 'values': row.values, 'revision': row.revision}
