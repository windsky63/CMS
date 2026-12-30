"""Scheduled record notifications. Optional version-pinned actions cannot trigger another automatic write."""
from platform_core.role_access import permission_read
from datetime import timedelta
from hashlib import sha256
import json

from django.core.exceptions import ValidationError
from django.utils import timezone
from pipecloud.services.rbac import require_permission
from platform_core.data import DataContext, query
from platform_core.events import publish
from platform_core.form_access import resolve
from platform_core.role_access import require


@permission_read()
def authorize(ctx, payload):
    require_permission(ctx.user,ctx.project,'project.edit')
    if (set(payload)-{'table_id','date','days','recipient','filter','action','behavior_revision','schema_revision'} or type(payload.get('table_id')) is not int
            or type(payload.get('days',0)) is not int or not 0<=payload.get('days',0)<=365
            or not isinstance(payload.get('filter',{}),dict)
            or any(payload.get(key) is not None and not isinstance(payload[key],str) for key in ('recipient','date','action'))):
        raise ValidationError('提醒规则无效')
    table=resolve(ctx.project,payload['table_id'])
    require(ctx.user,ctx.project,'form.design',table)
    if payload.get('action'):
        from platform_core.models import FormBehavior
        require(ctx.user,ctx.project,'form.record.edit',table)
        config=FormBehavior.objects.filter(table=table).first()
        action=config.transitions.get(payload['action']) if config and isinstance(payload['action'],str) else None
        if (not action or table.project_id!=ctx.project.pk or config.revision!=payload.get('behavior_revision')
                or table.revision!=payload.get('schema_revision') or action['to'] in action['from']):
            raise ValidationError('自动动作无效、存在自循环或版本已变化')
        require(ctx.user,ctx.project,action['permission'],table)
    fields={f['key']:f['type'] for f in table.fields}
    if (payload.get('date') and fields.get(payload['date'])!='date'
            or payload.get('recipient') and fields.get(payload['recipient'])!='member'
            or not payload.get('date') and not payload.get('filter')):
        raise ValidationError('请选择日期或触发条件及有效接收人')
    query(DataContext(ctx.user,ctx.project,'notifications'),table.pk,
          {'filter':payload.get('filter',{}),'page_size':1})


def execute(job,payload):
    ctx=job.context
    authorize(ctx,payload)
    today=timezone.localdate()
    date=payload.get('date')
    recipient=payload.get('recipient')
    conditions=[payload['filter']] if payload.get('filter') else []
    if date:
        conditions.extend([{'field':date,'op':'gte','value':today.isoformat()},
                           {'field':date,'op':'lte','value':(today+timedelta(days=payload.get('days',0))).isoformat()}])
    data=query(DataContext(ctx.user,ctx.project,'notifications'),payload['table_id'],
               {'filter':{'all':conditions},'page_size':500})
    if data['total']>500:
        raise ValidationError('命中超过 500 条，请缩小提醒条件')
    rule=sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:24]
    count=changed=0
    with job.atomic():
        if payload.get('action'):
            from pipecloud.models import Project
            from platform_core.models import FormBehavior,RecordRevision
            from platform_core.record_actions import perform
            if data['total']>50:
                raise ValidationError('批量自动动作最多 50 条，请缩小条件')
            Project.objects.select_for_update().get(pk=ctx.project.pk)
            authorize(ctx,payload)
            transition=FormBehavior.objects.get(table_id=payload['table_id']).transitions[payload['action']]

        for row in data['rows']:
            if payload.get('action'):
                if row['state'] not in transition['from']:
                    continue
                latest=RecordRevision.objects.filter(table_id_value=payload['table_id'],row_id_value=row['id']).order_by('-pk').first()
                if latest and latest.source=='scheduled_action':
                    continue
                perform(DataContext(ctx.user,ctx.project,'notifications'),payload['table_id'],
                    {'revision':row['revision'],'schemaRevision':payload['schema_revision']},
                    row['id'],payload['action'],source='scheduled_action')
                changed+=1
            user=row['values'].get(recipient) if recipient else ctx.user.pk
            if not user:
                continue
            stamp=row['values'][date] if date else row['revision']
            title=f"记录 #{row['id']} 将于 {stamp} 到期" if date else f"记录 #{row['id']} 满足提醒条件"
            publish('notification.requested',project_id=ctx.project.pk,user_ids=[user],
                    key=f"rule.{ctx.project.pk}.{rule}.{row['id']}.{stamp}",title=title,
                    resource={'type':'record','table_id':payload['table_id'],'id':row['id']})
            count+=1
        job.complete({'matched':data['total'],'requested':count,'changed':changed})
    return {}
