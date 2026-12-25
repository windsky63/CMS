"""Bounded, typed query expressions. No arbitrary ORM lookups or SQL supplied by callers."""
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, F
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Replace, Substr
from .field_types import NUMERIC, STRUCTURED

OPS = {'eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'startswith', 'isnull'}


def fields_for(table): return {field['key']: field for field in table.fields}


def typed(queryset, table, key):
    field = fields_for(table).get(key)
    if not field: raise ValidationError(f'未知字段：{key}')
    alias = '_field_' + key
    if field.get('query_index'):
        from django.db import connection
        from django.db.models.expressions import RawSQL
        from pipecloud.services.business_table_storage import table_model
        physical=table_model(table);name=physical._meta.db_table;quote=connection.ops.quote_name
        if name not in queryset.query.extra_tables:
            queryset=queryset.extra(tables=[name],where=[f'{quote(name)}.{quote("id")}={quote(queryset.model._meta.db_table)}.{quote("id")}'])
        expression=RawSQL(f'{quote(name)}.{quote(key)}',[],output_field=physical._meta.get_field(key))
        return queryset.annotate(**{alias:expression}),alias
    expression = models.Case(
        models.When(Q(**{f'values__{key}': None}) | Q(**{f'values__{key}__isnull': True}), then=models.Value(None)),
        default=KeyTextTransform(key, 'values'), output_field=models.TextField())
    if field['type'] in NUMERIC: expression = Cast(expression, models.DecimalField(max_digits=38, decimal_places=12))
    elif field['type']=='member':expression=Cast(expression,models.BigIntegerField())
    elif field['type']=='datetime': expression=Cast(Substr(Replace(expression,models.Value('T'),models.Value(' ')),1,26),models.DateTimeField())
    elif field['type'] == 'date': expression = Cast(expression, models.DateField())
    else: expression = Cast(expression, models.TextField())
    return queryset.annotate(**{alias: expression}), alias


def validate_filter(table, expression, allowed=None, depth=0, budget=None):
    if budget is None: budget = [0]
    budget[0] += 1
    if depth > 6 or budget[0] > 100 or not isinstance(expression, dict): raise ValidationError('筛选条件过深、过多或格式无效')
    if not expression: return
    for group in ('all', 'any'):
        if set(expression) == {group}:
            if not isinstance(expression[group], list) or len(expression[group]) > 50: raise ValidationError('筛选分组无效')
            for item in expression[group]: validate_filter(table, item, allowed, depth+1, budget)
            return
    if set(expression) == {'not'}:
        validate_filter(table, expression['not'], allowed, depth+1, budget); return
    if set(expression) != {'field', 'op', 'value'}: raise ValidationError('筛选条件须包含 field/op/value')
    key, op, value = expression['field'], expression['op'], expression['value']
    if not isinstance(key, str) or key not in fields_for(table) or allowed is not None and key not in allowed: raise ValidationError('筛选字段不可访问')
    if op not in OPS: raise ValidationError('筛选操作无效')
    if fields_for(table)[key]['type'] in STRUCTURED and op!='isnull':raise ValidationError('结构字段仅支持空值筛选')
    if op == 'in' and (not isinstance(value, list) or len(value) > 100): raise ValidationError('in 筛选最多接受 100 项')
    if op == 'isnull' and type(value) is not bool: raise ValidationError('isnull 需要布尔值')
    if isinstance(value, (dict, list)) and op != 'in': raise ValidationError('筛选值无效')
    if op in ('contains', 'startswith') and fields_for(table)[key]['type'] != 'text': raise ValidationError('文本筛选只适用于文本字段')


def compile_filter(queryset, table, expression, actor=None, allowed=None):
    validate_filter(table, expression, allowed)
    def build(queryset, node):
        if not node: return queryset, Q(pk__isnull=False)
        for group in ('all', 'any'):
            if group in node:
                result = Q(pk__isnull=False) if group == 'all' else Q(pk__in=[])
                for item in node[group]:
                    queryset, clause = build(queryset, item)
                    result = result & clause if group == 'all' else result | clause
                return queryset, result
        if 'not' in node:
            queryset, clause = build(queryset, node['not']); return queryset, ~clause
        key, op, value = node['field'], node['op'], node['value']
        def normalized(value):
            if value == '$user.id': value = getattr(actor, 'pk', None)
            elif value == '$user.username': value = actor.get_username() if actor else None
            from pipecloud.services.business_tables import _normalize_base
            field = dict(fields_for(table)[key], required=False)
            result = _normalize_base(field, value)
            if field['type'] == 'boolean' and result is not None: return 'true' if result else 'false'
            return result
        queryset, alias = typed(queryset, table, key)
        if op == 'isnull': return queryset, Q(**{alias+'__isnull': value})
        value = [normalized(v) for v in value] if op == 'in' else normalized(value)
        if value is None and op not in ('eq', 'ne'): raise ValidationError('空值只能用于等于、不等于或 isnull 筛选')
        lookup = {'eq': 'exact', 'ne': 'exact', 'contains': 'icontains', 'startswith': 'istartswith'}.get(op, op)
        clause = Q(**{alias+'__'+lookup: value})
        if fields_for(table)[key]['unique'] and fields_for(table)[key]['type']!='boolean' and op in ('eq','in') and value is not None and not (op=='in' and None in value):
            from pipecloud.models import BusinessTableKey
            from pipecloud.services.business_tables import key_value
            values=value if op=='in' else [value]
            ids=BusinessTableKey.objects.filter(table=table,field=key,value__in=[key_value(item) for item in values]).values('row_id')
            clause=Q(pk__in=ids)&clause
        return queryset, ~clause if op == 'ne' else clause
    queryset, clause = build(queryset, expression)
    return queryset.filter(clause)
