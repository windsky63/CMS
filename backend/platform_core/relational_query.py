"""Bounded relation dimensions using authorized correlated subqueries, not Python joins."""
from platform_core.role_access import permission_read
from .grouping import group_column
from django.core.exceptions import ValidationError
from django.db.models import OuterRef,Subquery,Count,Sum,Avg,Min,Max
from pipecloud.models import BusinessTableLink
from .form_access import resolve
from .data_access import scoped_rows
from .query_language import compile_filter,typed,fields_for
from .field_types import STRUCTURED,NUMERIC
from .data import describe,query


@permission_read()
def base(ctx,table_id,spec):
    ctx.require('form.view');table=resolve(ctx.project,table_id)
    config=spec.get('related_group')
    if not isinstance(config,dict) or set(config)-{'source','field','name','via'} or not all(isinstance(config.get(k),str) for k in ('field','source')) or not isinstance(config.get('via',''),str) or not isinstance(config.get('name'),str) or not config['name'].isidentifier() or config['name'].startswith('_') or config['name'] in fields_for(table):raise ValidationError('关联维度配置无效')
    field=fields_for(table).get(config['source']);reference=field.get('reference') if field else None
    if not reference or not reference['table'].startswith('custom:'):raise ValidationError('关联维度须使用 CMS 表单关联')
    rows=scoped_rows(ctx.project,ctx.actor,table)
    parent='pk'
    # Each (source, field) has a single target. Check every hop before using it.
    for index,key in enumerate([config['source']]+([config['via']] if config.get('via') else [])):
        if index:
            reference=fields_for(target).get(key,{}).get('reference')
            if not reference or not reference['table'].startswith('custom:'):
                raise ValidationError('第二层维度须使用业务表单关联')
        target=resolve(ctx.project,int(reference['table'].split(':')[1]))
        targets=scoped_rows(ctx.project,ctx.actor,target)
        linked=BusinessTableLink.objects.filter(source_id=OuterRef(parent),field=key,
            target_id__in=targets.values('pk')).values('target_id')[:1]
        parent=f'_relation_id_{index}'
        rows=rows.annotate(**{parent:Subquery(linked)})
    remote=fields_for(target).get(config['field'])
    if not remote or remote['type'] in STRUCTURED:raise ValidationError('目标维度不存在或不支持分组')
    targets,alias=typed(targets,target,config['field'])
    value=targets.filter(pk=OuterRef(parent)).values(alias)[:1]
    rows=rows.annotate(_relation_value=Subquery(value))
    rows=compile_filter(rows,table,spec.get('filter',{}),ctx.actor)
    return table,target,remote,rows


@permission_read()
def aggregate(ctx,table_id,spec,*,periods=None):
    if set(spec)-{'filter','group_by','metrics','related_group'}:raise ValidationError('关联指标参数无效')
    table,target,remote,rows=base(ctx,table_id,spec)
    group=spec.get('group_by',[]);metrics=spec.get('metrics',[]);name=spec['related_group']['name']
    if not isinstance(group,list) or len(group)>2 or len(set(group))!=len(group) or not isinstance(metrics,list) or not 1<=len(metrics)<=20:raise ValidationError('关联分组或指标数量无效')
    aliases=['_relation_value'];known=fields_for(table)
    for key in group:
        if key not in known or known[key]['type'] in STRUCTURED:raise ValidationError('分组字段无效')
        rows,alias=group_column(rows,table,key,periods or {});aliases.append(alias)
    expressions={}
    for metric in metrics:
        if not isinstance(metric,dict) or set(metric)-{'name','op','field'}:raise ValidationError('指标无效')
        label=metric.get('name');op=metric.get('op');key=metric.get('field')
        if not isinstance(label,str) or not label.isidentifier() or label.startswith('_') or label in expressions or label in [name,*group]:raise ValidationError('指标名称无效或重复')
        if op=='count' and key is None:expression=Count('pk')
        else:
            if key not in known or known[key]['type'] in STRUCTURED or op not in {'count','distinct','sum','avg','min','max'}:raise ValidationError('指标字段无效')
            if op in {'sum','avg'} and known[key]['type'] not in NUMERIC:raise ValidationError('求和平均需要数字字段')
            rows,alias=typed(rows,table,key);expression=Count(alias,distinct=True) if op=='distinct' else {'count':Count,'sum':Sum,'avg':Avg,'min':Min,'max':Max}[op](alias)
        expressions[label]=expression
    result=list(rows.order_by().values(*aliases).annotate(**expressions).order_by(*aliases)[:1001])
    if len(result)>1000:raise ValidationError('分组超过 1000 项，请缩小范围')
    return {'table':describe(ctx,table),'groups':[{**{key:item[alias] for key,alias in zip([name,*group],aliases)},**{key:item[key] for key in expressions}} for item in result],
            'group_by':[name,*group],'metrics':metrics,'related_label':remote['label']}


@permission_read()
def drill(ctx,table_id,spec,values,page=1,*,periods=None):
    table,target,remote,rows=base(ctx,table_id,spec)
    config=spec['related_group'];keys=[config['name'],*spec.get('group_by',[])]
    if not isinstance(values,dict) or set(values)!=set(keys):raise ValidationError('明细维度无效')
    from pipecloud.services.business_tables import normalize
    value=normalize(dict(remote,required=False),values[config['name']])
    rows=rows.filter(_relation_value=value)
    from .grouping import group_filter
    for key in spec.get('group_by',[]):
        rows=compile_filter(rows,table,group_filter(fields_for(table)[key],values[key],(periods or {}).get(key)),ctx.actor)
    # Reuse the regular record payload, attachment metadata and pagination.
    from .data import query as ordinary
    return ordinary(ctx,table_id,{'page':page,'page_size':50},row_scope=rows)
