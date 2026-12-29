from datetime import date, datetime, time, timedelta
from decimal import Decimal, DecimalException
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.db.models import DateField, F, Func
from django.db.models.functions import TruncMonth, TruncQuarter, TruncWeek, TruncYear

from .query_language import fields_for, typed


# CMS reports use the same UTC+08 business day on all MySQL connections.
PERIODS = {'day':None,'week':TruncWeek,'month':TruncMonth,'quarter':TruncQuarter,'year':TruncYear}


def group_column(rows,table,key,periods):
    rows, alias = typed(rows,table,key)
    if key not in periods:
        return rows,alias
    period = periods[key]
    kind = fields_for(table)[key]['type']
    if kind not in ('date','datetime') or period not in PERIODS:
        raise ValidationError('日期分组字段或周期无效')
    column = F(alias)
    if kind == 'datetime':
        column = Func(column,template='DATE(DATE_ADD(%(expressions)s, INTERVAL 8 HOUR))',output_field=DateField())
    if PERIODS[period]:
        column = PERIODS[period](column,output_field=DateField())
    name = '_period_' + key
    return rows.annotate(**{name:column}),name


def group_filter(field, value, period=None):
    key = field['key']
    if value is None:
        return {'field':key,'op':'isnull','value':True}
    if not period:
        if field['type']=='boolean' and value in ('true','false'):
            value = value == 'true'
        return {'field':key,'op':'eq','value':value}
    try:
        start = date.fromisoformat(str(value))
        if period in ('day','week'):
            end = start + timedelta(days=7 if period=='week' else 1)
        else:
            month = start.month-1 + {'month':1,'quarter':3,'year':12}[period]
            end = date(start.year+month//12,month%12+1,1)
    except (ValueError,OverflowError,KeyError) as exc:
        raise ValidationError('日期分组值无效') from exc
    def boundary(day):
        if field['type']=='datetime':
            return datetime.combine(day,time.min,ZoneInfo('Asia/Shanghai')).isoformat()
        return day.isoformat()
    return {'all':[{'field':key,'op':'gte','value':boundary(start)},
                   {'field':key,'op':'lt','value':boundary(end)}]}


def calculated(result, metrics):
    known = {m['name'] for m in result['metrics']}
    for metric in metrics:
        if metric['op'] != 'calculate':
            continue
        name = metric.get('name')
        if (set(metric) != {'name','op','left','right','operator'} or not isinstance(name,str)
                or not name.isidentifier() or name.startswith('_') or name in known or name in result['group_by']
                or metric['left'] not in known or metric['right'] not in known or metric['operator'] not in ('+','-','*','/')):
            raise ValidationError('计算指标须引用已有指标且名称不可重复')
        known.add(name)
        for row in result['groups']:
            left,right = row[metric['left']],row[metric['right']]
            if left is None or right is None:
                row[name]=None
                continue
            try:
                a,b = Decimal(str(left)),Decimal(str(right))
                row[name]={'+':lambda:a+b,'-':lambda:a-b,'*':lambda:a*b,'/':lambda:a/b if b else None}[metric['operator']]()
            except DecimalException as exc:
                raise ValidationError('计算指标只能使用数值') from exc
    result['metrics']=metrics
    return result
