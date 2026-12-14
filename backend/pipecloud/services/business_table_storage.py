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
        if field['type'] == 'number':
            definition = models.DecimalField(max_digits=38, decimal_places=12, **common)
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
    with connection.schema_editor() as editor:
        if model._meta.db_table not in existing:
            editor.create_model(model)
        elif old_fields is not None:
            old = _model(table.pk, json.dumps(old_fields, sort_keys=True))
            before = {f.name: f for f in old._meta.local_fields}
            after = {f.name: f for f in model._meta.local_fields}
            for name, field in after.items():
                if name not in before:
                    editor.add_field(model, field)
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
    table_model(table).objects.update_or_create(pk=row.pk, defaults=row.values)


def delete_row(table, row):
    table_model(table).objects.filter(pk=row.pk).delete()
