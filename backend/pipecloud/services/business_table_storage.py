"""Each user-created business table has its own physical database table."""
from functools import lru_cache
from hashlib import sha256
import json

from django.db import connection, models


@lru_cache(maxsize=256)
def _model(table_id, encoded_fields):
    fields = json.loads(encoded_fields)
    attrs = {'__module__': __name__, 'id': models.BigIntegerField(primary_key=True)}
    for field in fields:
        common = {'null': True, 'blank': True, 'verbose_name': field['label'], 'unique': field['unique']}
        if field.get('query_index'):common['db_index']=True
        if field['type'] == 'number':
            definition = models.DecimalField(max_digits=38, decimal_places=12, **common)
        elif field['type'] in {'integer','member'}:
            definition=models.BigIntegerField(**common)
        elif field['type']=='money':
            definition=models.DecimalField(max_digits=20,decimal_places=2,**common)
        elif field['type']=='datetime':
            definition=models.DateTimeField(**common)
        elif field['type'] in {'json','attachment'}:
            definition=models.JSONField(**common)
        elif field['type'] == 'date':
            definition = models.DateField(**common)
        elif field['type'] == 'boolean':
            definition = models.BooleanField(**common)
        else:
            definition = models.CharField(max_length=255, **common) if field['unique'] else models.TextField(**common)
        attrs[field['key']] = definition
    attrs['Meta'] = type('Meta', (), {'app_label': 'pipecloud_user_tables', 'managed': False, 'db_table': f'pipecloud_user_table_{int(table_id)}'})
    suffix = sha256(encoded_fields.encode()).hexdigest()[:12]
    return type(f'UserTable{table_id}_{suffix}', (models.Model,), attrs)


def table_model(table):
    return _model(table.pk, json.dumps(table.fields, sort_keys=True))


def sync_structure(table, old_fields=None):
    model = table_model(table)
    existing = connection.introspection.table_names()
    if old_fields is not None and any(field.get('query_index') and not next((old for old in old_fields if old['key']==field['key']),{}).get('query_index') for field in table.fields):
        from pipecloud.models import BusinessTableRow
        if model._meta.db_table not in existing or BusinessTableRow.all_objects.filter(table=table).exclude(pk__in=model.objects.values('pk')).exists():
            raise ValueError('物理业务表与记录不一致，请先修复数据后启用查询加速')
    with connection.schema_editor() as editor:
        if model._meta.db_table not in existing:
            editor.create_model(model)
        elif old_fields is not None:
            old = _model(table.pk, json.dumps(old_fields, sort_keys=True))
            before = {f.name: f for f in old._meta.local_fields}
            after = {f.name: f for f in model._meta.local_fields}
            with connection.cursor() as cursor:
                actual={column.name for column in connection.introspection.get_table_description(cursor,model._meta.db_table)}
            for name, field in after.items():
                if name not in before:
                    if name not in actual:editor.add_field(model, field)
                elif field.deconstruct()[1:] != before[name].deconstruct()[1:]:
                    editor.alter_field(model, before[name], field)
            for name, field in before.items():
                if name not in after:
                    editor.remove_field(old, field)


def drop_table(table):
    model = table_model(table)
    if model._meta.db_table in connection.introspection.table_names():
        with connection.schema_editor() as editor:
            editor.delete_model(model)


def write_row(table, row):
    from datetime import datetime
    values={field['key']:datetime.fromisoformat(row.values[field['key']]) if field['type']=='datetime' and row.values.get(field['key']) else row.values.get(field['key']) for field in table.fields}
    table_model(table).objects.update_or_create(pk=row.pk, defaults=values)


def create_rows(table, rows):
    """Insert mirrors for newly allocated records; never upsert existing data."""
    from datetime import datetime
    model = table_model(table)
    records = [model(pk=row.pk, **{
        field['key']: datetime.fromisoformat(row.values[field['key']])
        if field['type'] == 'datetime' and row.values.get(field['key']) else row.values.get(field['key'])
        for field in table.fields
    }) for row in rows]
    model.objects.bulk_create(records, batch_size=500)


def update_rows(table, rows):
    from datetime import datetime
    model = table_model(table)
    records = [model(pk=row.pk, **{
        field['key']: datetime.fromisoformat(row.values[field['key']])
        if field['type'] == 'datetime' and row.values.get(field['key']) else row.values.get(field['key'])
        for field in table.fields
    }) for row in rows]
    if model.objects.filter(pk__in=[row.pk for row in rows]).count() != len(rows):
        raise ValueError('业务物理表与记录不一致，已停止批量更新')
    model.objects.bulk_update(records, [field['key'] for field in table.fields], batch_size=200)


def delete_rows(table, ids):
    table_model(table).objects.filter(pk__in=ids).delete()


def delete_row(table, row):
    delete_rows(table, [row.pk])


def _boolean_models(table, field_key, plan_id):
    from copy import deepcopy
    original = next(field for field in table.fields if field['key'] == field_key)
    old_name, staged_name = f'__erp_old_{int(plan_id)}', f'__erp_new_{int(plan_id)}'
    staged = {**deepcopy(original), 'key': staged_name, 'type': 'boolean', 'unique': False, 'required': False}
    boolean = [{**field, 'type': 'boolean'} if field['key'] == field_key else field for field in table.fields]
    before = [{**field, 'key': old_name, 'type': 'text'} if field['key'] == field_key else field for field in table.fields]
    encode = lambda fields: _model(table.pk, json.dumps(fields, sort_keys=True))
    return old_name, staged_name, encode([*table.fields, staged]), encode(boolean), encode(before)


def _physical_columns(table):
    with connection.cursor() as cursor:
        return {column.name for column in connection.introspection.get_table_description(cursor, table_model(table)._meta.db_table)}


def stage_boolean_column(table, field_key, plan_id, values, checkpoint=None):
    """Keep the original text column intact while filling a typed temporary column."""
    from django.core.exceptions import ValidationError
    old_name, staged_name, staged, _, _ = _boolean_models(table, field_key, plan_id)
    actual = _physical_columns(table)
    if old_name in actual:
        return  # The swap has started; original values are already preserved.
    if field_key not in actual:
        raise ValidationError('原字段物理列不存在，升级已停止')
    if staged_name not in actual:
        with connection.schema_editor() as editor:
            editor.add_field(staged, staged._meta.get_field(staged_name))
    for offset in range(0, len(values), 500):
        if checkpoint:
            checkpoint()
        rows = [staged(pk=pk, **{staged_name: value}) for pk, value in values[offset:offset + 500]]
        staged.objects.bulk_update(rows, [staged_name], batch_size=500)


def swap_boolean_column(table, field_key, plan_id):
    """Recoverable renames avoid MySQL's lossy implicit text-to-boolean cast."""
    from django.core.exceptions import ValidationError
    old_name, staged_name, staged, boolean, backup = _boolean_models(table, field_key, plan_id)
    actual = _physical_columns(table)
    if old_name in actual and field_key in actual and staged_name not in actual:
        return
    if staged_name not in actual or old_name in actual and field_key in actual:
        raise ValidationError('字段转换的物理列状态不一致，请核对升级记录')
    if old_name not in actual:
        with connection.schema_editor() as editor:
            editor.alter_field(table_model(table), table_model(table)._meta.get_field(field_key), backup._meta.get_field(old_name))
    with connection.schema_editor() as editor:
        editor.alter_field(staged, staged._meta.get_field(staged_name), boolean._meta.get_field(field_key))


def finish_boolean_column(table, field_key, plan_id):
    old_name, staged_name, _, _, backup = _boolean_models(table, field_key, plan_id)
    actual = _physical_columns(table)
    with connection.schema_editor() as editor:
        if old_name in actual:
            editor.remove_field(backup, backup._meta.get_field(old_name))
