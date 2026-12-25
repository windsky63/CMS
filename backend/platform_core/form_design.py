"""Registered protection of plugin-owned form contracts, including retained plugins."""
from django.core.exceptions import ValidationError
from django.utils.module_loading import import_string
from .registry import discover


def policies(table_ids):
    result={}
    for plugin in discover().values():
        if plugin.form_design_policy:
            for table_id,policy in import_string(plugin.form_design_policy)(table_ids).items():
                existing=result.setdefault(table_id,{})
                for key,value in policy.items():
                    existing[key]=existing.get(key,False) or value
    return result


def policy(table):
    return policies([table.pk]).get(table.pk,{})


def assert_definition(table, fields):
    if not table or not policy(table).get('schema_locked'):return
    structural=lambda items:{item['key']:{key:value for key,value in item.items() if key not in {'label','layout'}} for item in items}
    if structural(fields)!=structural(table.fields):
        raise ValidationError('插件业务表单的字段结构由插件维护，只能调整显示名称和布局')


def assert_action(table,action):
    if policy(table).get(f'{action}_locked'):
        raise ValidationError('插件业务表单的结构和业务规则由插件维护')
