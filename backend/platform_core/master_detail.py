"""Atomic master-detail operations on existing form reference contracts."""
from platform_core.role_access import permission_read
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import Project
from .data import write,query,batch
from .form_access import resolve
from .record_lifecycle import delete_many


def relation(ctx,master,table_id,field_key,write_access=False):
    child=resolve(ctx.project,table_id,write=write_access)
    if child.pk==master.pk or child.project_id!=master.project_id:raise ValidationError('主子表须属于同一应用，且不能为同一张表')
    field=next((item for item in child.fields if item['key']==field_key),None)
    ref=field.get('reference') if field else None
    if not ref or ref['table']!=f'custom:{master.pk}':raise ValidationError('子表字段须关联当前主表唯一键')
    return child,field,ref['field']


def validate_summary(child,config):
    from pipecloud.services.business_tables import normalize
    fields={f['key']:f for f in child.fields}
    key=config.get('field')
    if config['op']!='count' and (key not in fields or fields[key]['type'] not in ('number','integer','money')):
        raise ValidationError('请选择子表数值字段')
    where=config.get('where')
    if where:
        if where not in fields or fields[where]['type'] not in ('text','boolean','number','integer','money','enum','date') or fields[where].get('control'):
            raise ValidationError('汇总条件字段无效')
        config['value']=normalize(dict(fields[where],required=True),config.get('value'))


def summary(ctx,master_id,row_id,node_id):
    from .data_access import scoped_rows
    master=resolve(ctx.project,master_id)
    row=scoped_rows(ctx.project,ctx.actor,master).get(pk=row_id)
    layout=getattr(getattr(master,'presentation',None),'layout',[])
    node=next((n for n in layout if n['id']==node_id and n.get('summary')),None)
    if not node:
        raise ValidationError('未配置子表汇总')
    child,field,key=relation(ctx,master,node['table_id'],node['field'])
    config=node['summary']
    validate_summary(child,config)
    if row.values.get(key) is None:
        raise ValidationError('主记录关联键为空')
    terms=[{'field':field['key'],'op':'eq','value':row.values[key]}]
    if config.get('where'):
        terms.append({'field':config['where'],'op':'eq','value':config['value']})
    metric={'op':config['op'],'name':'summary'}
    if metric['op']!='count':
        metric['field']=config['field']
    result=query(ctx,child.pk,{'metrics':[metric],'filter':{'all':terms}})
    label=next((f['label'] for f in child.fields if f['key']==metric.get('field')),'')
    return {'value':result['groups'][0]['summary'],'name':child.name+' · '+label,'op':metric['op']}


@permission_read()
def children(ctx,master_id,row_id,child_id,field_key):
    ctx.require('form.view');master=resolve(ctx.project,master_id)
    from .data_access import scoped_rows
    row=scoped_rows(ctx.project,ctx.actor,master).get(pk=row_id)
    child,field,key=relation(ctx,master,child_id,field_key)
    value=row.values.get(key)
    if value is None:raise ValidationError('主记录关联键为空')
    return query(ctx,child.pk,{'page_size':500,'filter':{'field':field_key,'op':'eq','value':value}})


def save(ctx,master_id,body):
    from .write_preparation import prepared_writes
    groups = body.get('details', [])
    if not isinstance(groups, list) or len(groups) > 10 or any(not isinstance(group, dict) for group in groups):
        raise ValidationError('主子表明细最多 10 组且格式须有效')
    with prepared_writes(ctx.project, [master_id, *(group.get('table_id') for group in groups)]):
        return _save(ctx, master_id, body)


@transaction.atomic
def _save(ctx,master_id,body):
    master=resolve(ctx.project,master_id,write=True)
    Project.objects.select_for_update().get(pk=master.project_id)
    groups=body.get('details',[])
    if not isinstance(groups,list) or len(groups)>10:raise ValidationError('主子表明细最多 10 组')
    master_payload=body.get('master')
    if not isinstance(master_payload,dict):raise ValidationError('主记录请求无效')
    master_result=write(ctx,master.pk,master_payload,master_payload.get('id'))
    # Read canonical values even for an actor with write-only permissions.
    row=master.rows.get(pk=master_result['id']);results=[];seen=set();count=0
    for group in groups:
        if not isinstance(group,dict):raise ValidationError('明细格式无效')
        child,field,key=relation(ctx,master,group.get('table_id'),group.get('field'),True)
        value=row.values.get(key)
        if value is None:raise ValidationError('主记录关联键为空')
        records=group.get('records',[])
        if not isinstance(records,list):raise ValidationError('明细记录格式无效')
        saved=[];pending=[];deleting=[]
        def flush_deletes():
            if deleting:
                delete_many(ctx.project,ctx.actor,child.pk,deleting,schema_revision=group.get('schemaRevision') or 0)
                deleting.clear()
        existing = {item.pk: item for item in child.rows.filter(pk__in=[record.get('id') for record in records if isinstance(record, dict) and record.get('id')])}
        def flush():
            if pending:
                try:
                    with transaction.atomic():
                        saved.extend(batch(ctx, child.pk, {'schemaRevision': group.get('schemaRevision'), 'records': pending}))
                except (ValidationError,ValueError) as error:
                    # Replay in a savepoint only on error to identify the failing row.
                    with transaction.atomic():
                        for index, item in enumerate(pending,1):
                            try:
                                write(ctx,child.pk,{**item,'schemaRevision':group.get('schemaRevision')},item.get('id'))
                            except (ValueError,ValidationError) as cause:
                                raise type(cause)(f'{child.name} · 第 {len(saved)+index} 条变更：{cause}') from cause
                        raise error
                pending.clear()
        for record in records:
            count+=1
            if count>500 or not isinstance(record,dict):raise ValidationError('单次明细最多 500 条')
            pk=record.get('id')
            if pk:
                if (child.pk,pk) in seen:raise ValidationError('明细记录重复')
                seen.add((child.pk,pk))
                previous=existing.get(pk)
                if previous is None: raise child.rows.model.DoesNotExist('明细不存在')
                if previous.values.get(field['key'])!=value:raise ValidationError('不能操作其他主记录的明细')
            if record.get('delete'):
                if not pk:raise ValidationError('删除明细须提供记录标识')
                flush()
                deleting.append(record);continue
            flush_deletes()
            values=record.get('values',{})
            if not isinstance(values,dict):raise ValidationError('明细字段无效')
            pending.append({'id':pk,'revision':record.get('revision'),'values':{**values,field['key']:value}})
        flush_deletes()
        flush()
        results.append({'table_id':child.pk,'rows':saved})
    return {'master':master_result,'details':results}
