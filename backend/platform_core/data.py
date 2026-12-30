"""Public, permission-aware form data contract. Plugins pass an explicit user/application context."""
from platform_core.role_access import permission_read
from dataclasses import dataclass
from .grouping import group_column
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


@permission_read()
def describe(context, table, *, row_count=None, count_rows=True):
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
    from .role_access import scoped_codes
    codes = scoped_codes(context.actor, context.project, table)
    if row_count is None and count_rows: row_count = permissions.scoped_rows(context.project, context.actor, table).count()
    return {**forms.describe(table, row_count=row_count,statistics=count_rows), **describe_access(table, context.project), 'permissions': sorted(codes),
            'fields': fields,
            'rowCount': row_count}


@permission_read()
def _record_query(context, table_id, spec, row_scope=None):
    context.require('form.view')
    spec = {} if spec is None else spec
    if not isinstance(spec, dict) or set(spec)-{'filter','sort','fields','page','page_size','group_by','metrics','expand','cursor','system'}: raise ValidationError('查询参数无效')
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
    return table,rows,columns,queryable


@permission_read()
def query(context, table_id, spec=None, *, row_scope=None, periods=None):
    spec = {} if spec is None else spec
    table,rows,columns,queryable=_record_query(context,table_id,spec,row_scope)
    group=spec.get('group_by',[]);metrics=spec.get('metrics',[])
    if not isinstance(group,list) or len(group)>3 or any(key not in queryable for key in group): raise PermissionDenied('分组字段不可用')
    if not isinstance(metrics,list) or len(metrics)>20: raise ValidationError('指标格式或数量无效')
    if any(fields_for(table)[key]['type'] in STRUCTURED for key in group):raise ValidationError('结构字段不能分组')
    if metrics or group:
        annotations={};aliases=[]
        for key in group: rows,alias=group_column(rows,table,key,periods or {});aliases.append(alias)
        for metric in metrics:
            if not isinstance(metric,dict) or set(metric)-{'name','op','field'}: raise ValidationError('指标格式无效')
            name,op,key=metric.get('name'),metric.get('op'),metric.get('field')
            if not isinstance(name,str) or not name.isidentifier() or name.startswith('_') or name in annotations or name in group: raise ValidationError('指标名称无效或重复')
            if op=='count' and key is None: expression=models.Count('pk')
            else:
                if key not in queryable or op not in ('count','distinct','sum','avg','min','max'): raise PermissionDenied('指标字段或操作不可用')
                if fields_for(table)[key]['type'] in STRUCTURED:raise ValidationError('结构字段不支持指标')
                if op in ('sum','avg') and fields_for(table)[key]['type'] not in NUMERIC: raise ValidationError('求和与平均仅支持数字字段')
                rows,alias=typed(rows,table,key)
                expression=models.Count(alias,distinct=True) if op=='distinct' else {'count':models.Count,'sum':models.Sum,'avg':models.Avg,'min':models.Min,'max':models.Max}[op](alias)
            annotations[name]=expression
        if aliases:
            result=list(rows.order_by().values(*aliases).annotate(**annotations).order_by(*aliases)[:1001])
            if len(result)>1000: raise ValidationError('分组超过 1000 项，请缩小范围')
            result=[{**{key:item[alias] for key,alias in zip(group,aliases)}, **{name:item[name] for name in annotations}} for item in result]
        else: result=[rows.aggregate(**annotations)]
        return {'table':describe(context,table),'groups':result,'group_by':group,'metrics':metrics}
    page,size=spec.get('page',1),spec.get('page_size',50)
    if type(page)is not int or type(size)is not int or page<1 or not 1<=size<=500: raise ValidationError('分页参数无效')
    cursor_info={}
    if 'cursor' in spec:
        if row_scope is not None:raise ValidationError('当前业务查询不支持连续浏览')
        from .cursor_pagination import page as cursor_page
        page_rows,cursor_info=cursor_page(context,table,rows,spec,size);total=pages=None
    else:
        total=rows.count();pages=max(1,(total+size-1)//size);page=min(page,pages)
        page_rows=list(rows[(page-1)*size:page*size].select_related('platform_metadata'))
    records=[]
    expansions=spec.get('expand',[])
    if not isinstance(expansions,list) or len(expansions)>5: raise ValidationError('关联展开最多 5 项')
    with mutation(context.actor,context.project,context.source):
        for row in page_rows:
            payload=forms.record_payload(row)
            payload['values']={key:value for key,value in payload['values'].items() if key in columns}
            records.append(payload)
        if expansions:
            from .reference_expansion import expand
            expand(context,table,page_rows,records,expansions,queryable)
    from .registry import field_control
    directory = {f['key']:(field_control(f['control']) or {}).get('directory')
                 for f in table.fields if f.get('control') and f['key'] in columns}
    if directory:
        from .directory import members, label, Department
        people = {pk for rec in records for key,kind in directory.items() if kind=='people'
                  for pk in (rec['values'].get(key) or [])}
        departments = {rec['values'][key] for rec in records for key,kind in directory.items()
                       if kind=='department' and rec['values'].get(key)}
        names = {user.pk:label(user) for user in members(table.project).filter(pk__in=people)} if people else {}
        units = {str(row.pk):row.name for row in Department.objects.filter(pk__in=departments)}
        for rec in records:
            rec['directoryNames']={}
            for key,kind in directory.items():
                value=rec['values'].get(key)
                if value and kind=='people':
                    rec['directoryNames'][key]='、'.join(names.get(pk,'历史成员') for pk in value)
                if value and kind=='department':
                    rec['directoryNames'][key]=units.get(str(value),'历史部门')
    if spec.get('system') is True and records:
        from .models import RecordRevision
        from django.db.models import Min
        created = dict(RecordRevision.objects.filter(table_id_value=table.pk, row_id_value__in=[r.pk for r in page_rows],
                       previous={}).values('row_id_value').annotate(first=Min('created_at')).values_list('row_id_value','first'))
        from .directory import label
        from django.contrib.auth import get_user_model
        creators = {row.pk:row.platform_metadata.created_by_id for row in page_rows if hasattr(row,'platform_metadata')}
        users = {u.pk:label(u) for u in get_user_model().objects.filter(pk__in=set(creators.values()))}
        for rec,row in zip(records,page_rows):
            rec['system']={'created':created.get(row.pk),'updated':row.updated_at,'creator':users.get(creators.get(row.pk))}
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
    unfiltered_count = total if row_scope is None and not spec.get('filter') else None
    return {'table':describe(context,table,row_count=unfiltered_count,count_rows='cursor' not in spec),'rows':records,'total':total,'page':page,'page_size':size,'totalPages':pages,**cursor_info}


def record_batches(context,table_id,spec,*,size=500):
    """Bounded keyset batches for exports, retaining the caller's read snapshot."""
    if not isinstance(spec,dict) or set(spec)-{'filter','sort','fields'} or type(size)is not int or not 1<=size<=500:
        raise ValidationError('导出查询参数无效')
    table,rows,columns,_=_record_query(context,table_id,spec)
    ordering=rows.query.order_by
    boundary=models.Q(pk__isnull=False)
    while True:
        batch=list(rows.filter(boundary)[:size])
        if not batch:return
        yield [{'values':{key:value for key,value in row.values.items() if key in columns}} for row in batch]
        if len(batch)<size:return
        last=batch[-1];boundary=models.Q(pk__in=[]);equal=models.Q(pk__isnull=False)
        for order in ordering:
            descending=order.startswith('-');key=order.lstrip('-');value=getattr(last,key)
            if value is None:
                following=models.Q(pk__in=[]) if descending else models.Q(**{key+'__isnull':False})
            else:
                following=models.Q(**{key+('__lt' if descending else '__gt'):value})
                if descending:following |= models.Q(**{key+'__isnull':True})
            boundary |= equal & following
            equal &= models.Q(**{key:value})


@transaction.atomic
def write(context, table_id, payload, row_id=None):
    context.require('form.record.edit' if row_id else 'form.record.create')
    if not isinstance(payload,dict): raise ValidationError('记录请求无效')
    table=resolve(context.project,table_id,write=True)
    from .write_preparation import prepared_table
    if prepared_table(context.project,table_id) is None:Project.objects.select_for_update().get(pk=table.project_id)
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
    from .role_access import allows
    if not allows(context.actor,context.project,'form.view',row.table): result['values']={}
    return result


@transaction.atomic
def batch(context, table_id, payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('records'),list) or not 1<=len(payload['records'])<=500: raise ValidationError('每批接受 1 至 500 项记录')
    from itertools import groupby
    from .write_preparation import prepared_writes
    results=[]
    actions=set()
    for item in payload['records']:
        if not isinstance(item,dict) or set(item)-{'id','revision','values'}: raise ValidationError('批量记录格式无效')
        actions.add('form.record.edit' if item.get('id') else 'form.record.create')
    with permission_read():
        for action in sorted(actions): context.require(action)
    with prepared_writes(context.project, [table_id]), mutation(context.actor, context.project, context.source):
        for updating, records in groupby(payload['records'], key=lambda item: bool(item.get('id'))):
            entries=[{'schemaRevision':payload.get('schemaRevision'), **item} for item in records]
            saved=(forms.update_rows if updating else forms.create_rows)(context.project, table_id, entries)
            with permission_read():
                results.extend(receipt(context,row) for row in saved)
    return results
