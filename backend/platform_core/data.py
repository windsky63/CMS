"""Public, permission-aware form data contract. Plugins pass an explicit user/application context."""
from dataclasses import dataclass
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction, models
from pipecloud.models import BusinessTableRow, Project
from pipecloud.services import business_tables as forms
from pipecloud.services.rbac import require_permission
from .form_access import resolve, describe_access
from .record_context import mutation
from . import data_access as permissions
from .query_language import compile_filter, typed, fields_for
from .field_types import NUMERIC, STRUCTURED


@dataclass(frozen=True)
class DataContext:
    actor: object
    project: object
    source: str = 'plugin'

    def require(self, code):
        if self.actor is None: raise PermissionDenied('公共数据服务需要明确的操作用户')
        require_permission(self.actor, self.project, code)


def describe(context, table):
    context.require('form.view')
    allowed = permissions.readable_fields(context.project, context.actor, table)
    fields=[];dictionaries={}
    for field in table.fields:
        if field['key'] not in allowed:continue
        if field['type']=='dictionary':
            from .directory import dictionary
            key=tuple(sorted(field['dictionary'].items()))
            if key not in dictionaries:dictionaries[key]=dictionary(table.project,field['dictionary'])
            item=dictionaries[key]
            field={**field,'options':[{'title':entry['label'],'value':entry['key'],'props':{'disabled':not entry['active']}} for entry in item.items]}
        fields.append(field)
    from .role_access import allows
    from pipecloud.services.rbac import permissions_for
    codes = [code for code in permissions_for(context.actor, context.project) if allows(context.actor, context.project, code, table)]
    return {**forms.describe(table), **describe_access(table, context.project), 'permissions': sorted(codes),
            'fields': fields,
            'rowCount': permissions.scoped_rows(context.project, context.actor, table).count()}


def query(context, table_id, spec=None, *, row_scope=None):
    context.require('form.view')
    spec = {} if spec is None else spec
    if not isinstance(spec, dict) or set(spec)-{'filter','sort','fields','page','page_size','group_by','metrics','expand'}: raise ValidationError('查询参数无效')
    table = resolve(context.project, table_id)
    if table.schema_busy:
        raise ValidationError('表结构正在升级，请完成升级后再查询记录')
    allowed = permissions.readable_fields(context.project, context.actor, table)
    queryable = permissions.queryable_fields(context.project, context.actor, table)
    columns = spec.get('fields', [f['key'] for f in table.fields if f['key'] in allowed])
    if not isinstance(columns,list) or len(set(columns))!=len(columns) or any(key not in allowed for key in columns): raise PermissionDenied('查询包含不可读取字段')
    rows = permissions.scoped_rows(context.project, context.actor, table)
    if row_scope is not None:rows=rows.filter(pk__in=row_scope.values('pk'))
    rows = compile_filter(rows, table, spec.get('filter',{}), context.actor, queryable)
    sort = spec.get('sort',[])
    if not isinstance(sort,list) or len(sort)>5: raise ValidationError('排序字段最多 5 项')
    ordering=[]
    for item in sort:
        if not isinstance(item,dict) or set(item)-{'field','direction'} or item.get('field') not in queryable or item.get('direction','asc') not in ('asc','desc'): raise PermissionDenied('排序字段或方向不可用')
        if fields_for(table)[item['field']]['type'] in STRUCTURED:raise ValidationError('JSON 和附件字段不支持排序')
        rows,alias=typed(rows,table,item['field']);ordering.append(('-' if item.get('direction')=='desc' else '')+alias)
    rows=rows.order_by(*ordering,'pk')
    group=spec.get('group_by',[]);metrics=spec.get('metrics',[])
    if not isinstance(group,list) or len(group)>3 or any(key not in queryable for key in group): raise PermissionDenied('分组字段不可用')
    if not isinstance(metrics,list) or len(metrics)>20: raise ValidationError('指标格式或数量无效')
    if any(fields_for(table)[key]['type'] in STRUCTURED for key in group):raise ValidationError('结构字段不能分组')
    if metrics or group:
        annotations={};aliases=[]
        for key in group: rows,alias=typed(rows,table,key);aliases.append(alias)
        for metric in metrics:
            if not isinstance(metric,dict) or set(metric)-{'name','op','field'}: raise ValidationError('指标格式无效')
            name,op,key=metric.get('name'),metric.get('op'),metric.get('field')
            if not isinstance(name,str) or not name.isidentifier() or name.startswith('_') or name in annotations or name in group: raise ValidationError('指标名称无效或重复')
            if op=='count' and key is None: expression=models.Count('pk')
            else:
                if key not in queryable or op not in ('count','sum','avg','min','max'): raise PermissionDenied('指标字段或操作不可用')
                if fields_for(table)[key]['type'] in STRUCTURED:raise ValidationError('结构字段不支持指标')
                if op in ('sum','avg') and fields_for(table)[key]['type'] not in NUMERIC: raise ValidationError('求和与平均仅支持数字字段')
                rows,alias=typed(rows,table,key)
                expression={'count':models.Count,'sum':models.Sum,'avg':models.Avg,'min':models.Min,'max':models.Max}[op](alias)
            annotations[name]=expression
        if aliases:
            result=list(rows.order_by().values(*aliases).annotate(**annotations).order_by(*aliases)[:1001])
            if len(result)>1000: raise ValidationError('分组超过 1000 项，请缩小范围')
            result=[{**{key:item[alias] for key,alias in zip(group,aliases)}, **{name:item[name] for name in annotations}} for item in result]
        else: result=[rows.aggregate(**annotations)]
        return {'table':describe(context,table),'groups':result,'group_by':group,'metrics':metrics}
    page,size=spec.get('page',1),spec.get('page_size',50)
    if type(page)is not int or type(size)is not int or page<1 or not 1<=size<=500: raise ValidationError('分页参数无效')
    total=rows.count();pages=max(1,(total+size-1)//size);page=min(page,pages)
    records=[]
    expansions=spec.get('expand',[])
    if not isinstance(expansions,list) or len(expansions)>5: raise ValidationError('关联展开最多 5 项')
    with mutation(context.actor,context.project,context.source):
        for row in rows[(page-1)*size:page*size].select_related('platform_metadata'):
            payload=forms.record_payload(row)
            payload['values']={key:value for key,value in payload['values'].items() if key in columns}
            if expansions:
                payload['references']={}
                for expansion in expansions:
                    if not isinstance(expansion,dict) or set(expansion)-{'field','fields'} or expansion.get('field') not in queryable: raise PermissionDenied('关联字段不可用')
                    field=fields_for(table)[expansion['field']];value=row.values.get(field['key'])
                    if not field.get('reference'): raise ValidationError('字段未配置关联')
                    if value is None: continue
                    target,target_row=forms.resolve_reference(context.project,field['reference'],value)
                    if 'table' not in target: raise ValidationError('仅支持 CMS 表单关联展开')
                    if not permissions.scoped_rows(context.project,context.actor,target['table']).filter(pk=target_row.pk).exists(): continue
                    desired=expansion.get('fields',list(permissions.readable_fields(context.project,context.actor,target['table'])))
                    if not isinstance(desired,list) or any(k not in permissions.readable_fields(context.project,context.actor,target['table']) for k in desired): raise PermissionDenied('关联包含不可读取字段')
                    target_payload=forms.record_payload(target_row)
                    target_payload['values']={k:v for k,v in target_payload['values'].items() if k in desired}
                    payload['references'][field['key']]=target_payload
            records.append(payload)
    attachment_keys=[f['key'] for f in table.fields if f['type']=='attachment' and f['key'] in columns]
    member_keys=[f['key'] for f in table.fields if f['type']=='member' and f['key'] in columns]
    if member_keys:
        from django.contrib.auth import get_user_model
        from .directory import label
        ids={record['values'][key] for record in records for key in member_keys if record['values'].get(key)}
        names={user.pk:label(user) for user in get_user_model().objects.filter(pk__in=ids)}
        for record in records:record['memberNames']={key:names.get(record['values'].get(key),'历史成员') for key in member_keys if record['values'].get(key)}
    if attachment_keys:
        from .models import StoredFile
        ids={pk for record in records for key in attachment_keys for pk in (record['values'].get(key) or [])}
        names=dict(StoredFile.objects.filter(pk__in=ids).values_list('pk','name'))
        for record in records:
            record['attachmentFiles']={key:[{'id':pk,'name':names.get(pk,'附件')} for pk in record['values'].get(key) or []] for key in attachment_keys}
    return {'table':describe(context,table),'rows':records,'total':total,'page':page,'page_size':size,'totalPages':pages}


@transaction.atomic
def write(context, table_id, payload, row_id=None):
    context.require('form.record.edit' if row_id else 'form.record.create')
    if not isinstance(payload,dict): raise ValidationError('记录请求无效')
    table=resolve(context.project,table_id,write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    values=payload.get('values')
    if not isinstance(values,dict): raise ValidationError('记录字段无效')
    if row_id:
        previous=permissions.scoped_rows(context.project,context.actor,table,'update').get(pk=row_id)
        values={**previous.values,**values}
    with mutation(context.actor,context.project,context.source):
        row=forms.save_row(context.project,table_id,{**payload,'values':values},row_id)
        return receipt(context,row)


def receipt(context,row):
    result=forms.record_payload(row)
    from pipecloud.services.rbac import permissions_for
    if 'form.view' not in permissions_for(context.actor,context.project):result['values']={}
    return result


@transaction.atomic
def batch(context, table_id, payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('records'),list) or not 1<=len(payload['records'])<=500: raise ValidationError('每批接受 1 至 500 项记录')
    results=[]
    for item in payload['records']:
        if not isinstance(item,dict) or set(item)-{'id','revision','values'}: raise ValidationError('批量记录格式无效')
        results.append(write(context,table_id,{'schemaRevision':payload.get('schemaRevision'),'revision':item.get('revision'),'values':item.get('values')},item.get('id')))
    return results
