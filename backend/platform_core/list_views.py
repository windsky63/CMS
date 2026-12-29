from django.core.exceptions import ValidationError

DATES = {'date', 'datetime'}
SCHEMA = {
    'cards': {},
    'kanban': {'group': {'enum', 'dictionary', 'boolean', 'member'}},
    'calendar': {'start': DATES},
    'timeline': {'start': DATES},
    'gantt': {'start': DATES, 'end': DATES},
}


def list_views(value, fields, *, prune=False):
    if not isinstance(value, dict):
        raise ValidationError('数据视图设置无效')
    types = {field['key']: field['type'] for field in fields}
    result = {}
    for mode, options in value.items():
        schema = SCHEMA.get(mode)
        if (schema is not None and isinstance(options, dict) and options.keys() == schema.keys()
                and all(isinstance(options[k], str) and types.get(options[k]) in allowed
                        for k, allowed in schema.items())
                and len(set(options.values())) == len(options)):
            result[mode] = options
        elif not prune:
            raise ValidationError('请为视图选择有效字段，甘特图的起止字段不能相同')
    return result
