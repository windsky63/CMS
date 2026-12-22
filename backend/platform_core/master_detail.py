"""Atomic master-detail operations on existing form reference contracts."""
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import Project
from .data import write,query
from .form_access import resolve
from .record_lifecycle import delete


def relation(ctx,master,table_id,field_key,write_access=False):
    child=resolve(ctx.project,table_id,write=write_access)
    if child.pk==master.pk or child.project_id!=master.project_id:raise ValidationError('主子表须属于同一应用，且不能为同一张表')
    field=next((item for item in child.fields if item['key']==field_key),None)
    ref=field.get('reference') if field else None
    if not ref or ref['table']!=f'custom:{master.pk}':raise ValidationError('子表字段须关联当前主表唯一键')
    return child,field,ref['field']


def children(ctx,master_id,row_id,child_id,field_key):
    ctx.require('form.view');master=resolve(ctx.project,master_id)
    row=master.rows.get(pk=row_id)
    child,field,key=relation(ctx,master,child_id,field_key)
    value=row.values.get(key)
    if value is None:raise ValidationError('主记录关联键为空')
    return query(ctx,child.pk,{'page_size':500,'filter':{'field':field_key,'op':'eq','value':value}})


@transaction.atomic
def save(ctx,master_id,body):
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
        saved=[]
        for record in records:
            count+=1
            if count>500 or not isinstance(record,dict):raise ValidationError('单次明细最多 500 条')
            pk=record.get('id')
            if pk:
                if (child.pk,pk) in seen:raise ValidationError('明细记录重复')
                seen.add((child.pk,pk))
                previous=child.rows.get(pk=pk)
                if previous.values.get(field['key'])!=value:raise ValidationError('不能操作其他主记录的明细')
            if record.get('delete'):
                if not pk:raise ValidationError('删除明细须提供记录标识')
                delete(ctx.project,ctx.actor,child.pk,pk,record.get('revision'));continue
            values=record.get('values',{})
            if not isinstance(values,dict):raise ValidationError('明细字段无效')
            saved.append(write(ctx,child.pk,{'schemaRevision':group.get('schemaRevision'),'revision':record.get('revision'),'values':{**values,field['key']:value}},pk))
        results.append({'table_id':child.pk,'rows':saved})
    return {'master':master_result,'details':results}
