"""Anonymous, create-only form collection under a publisher's current authority."""
from platform_core.role_access import permission_read
from datetime import timedelta
from uuid import UUID
from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from pipecloud.models import BusinessTable
from pipecloud.services.rbac import require_permission
from . import data, data_access, record_rules
from .applications import application_plugin
from .form_access import private_form_query
from .models import FormCollectionLink, FormCollectionSubmission

SUPPORTED={'text','number','integer','money','boolean','date','datetime','enum','json','dictionary'}


@permission_read()
def managed_table(ctx, table_id):
    require_permission(ctx.user,ctx.project,'project.view')
    require_permission(ctx.user,ctx.project,'project.edit')
    require_permission(ctx.user,ctx.project,'form.design')
    table=BusinessTable.objects.exclude(private_form_query()).get(project=ctx.project,pk=table_id)
    from .role_access import require
    require(ctx.user,ctx.project,'form.design',table)
    data_access.authorize(ctx.project,ctx.user,table,'read')
    return table


def fields_for(table):
    behavior=record_rules.behavior(table)
    calculated=set(behavior.formulas) if behavior else set()
    from .registry import field_control
    fields=[]
    for field in table.fields:
        if field.get('lookup') or field.get('serial') or field['key'] in calculated: continue
        if field['type'] not in SUPPORTED or field.get('reference') or (field_control(field.get('control')) or {}).get('internal_only'):
            if field.get('required'): raise ValidationError('必填的关联、成员或附件字段暂不支持外链收集')
            continue
        fields.append(field)
    if not fields: raise ValidationError('此表单没有可供外部填写的字段')
    return fields


@permission_read()
def publisher(link):
    actor=link.created_by;table=link.table;project=table.project
    if not actor or not actor.is_active: raise PermissionDenied('外链已失效')
    application_plugin(project)
    if BusinessTable.objects.filter(pk=table.pk).filter(private_form_query()).exists():raise PermissionDenied('外链已失效')
    for code in ('project.view','project.edit','form.design','form.view','form.record.create'):require_permission(actor,project,code)
    data_access.authorize(project,actor,table,'read')
    data_access.authorize(project,actor,table,'create')
    from .role_access import require
    require(actor,project,'form.design',table)
    return data.DataContext(actor,project,source=f'public_form:{link.pk}')


def payload(link):
    return {'id':link.pk,'name':link.name,'table_id':link.table_id,'table_name':link.table.name,
            'enabled':link.enabled,'expires_at':link.expires_at,'revision':link.revision,
            'submission_count':link.submission_count,'created_at':link.created_at,'path':f'/collect/{link.token}'}


@permission_read()
def listing(ctx):
    require_permission(ctx.user,ctx.project,'project.view')
    require_permission(ctx.user,ctx.project,'form.design')
    from .form_access import accessible
    from .role_access import allowed_codes, grants
    tables=accessible(ctx.project,ctx.user).filter(project=ctx.project).exclude(private_form_query())
    snapshot = grants(ctx.user,ctx.project)
    groups = {}
    table_ids=[table.pk for table in tables.select_related(None).only('pk') if allowed_codes(ctx.user,ctx.project,
        {'form.design'},table,snapshot=snapshot,group_cache=groups)]
    return {'links':[payload(link) for link in FormCollectionLink.objects.filter(table_id__in=table_ids).select_related('table').order_by('-id')]}


@transaction.atomic
def save(ctx, body, link_id=None):
    if not isinstance(body,dict):raise ValidationError('外链配置无效')
    if link_id:
        link=FormCollectionLink.objects.select_for_update().select_related('table').get(pk=link_id,table__project=ctx.project)
        managed_table(ctx,link.table_id)
        if body.get('revision')!=link.revision:raise ValidationError('外链已被修改，请刷新后重试')
        if set(body)-{'revision','enabled'} or type(body.get('enabled')) is not bool:raise ValidationError('外链状态无效')
        if body['enabled']:
            publisher(link);fields_for(link.table)
        link.enabled=body['enabled'];link.revision+=1;link.save(update_fields=['enabled','revision'])
    else:
        if set(body)-{'table_id','name','expires_at'}:raise ValidationError('外链配置无效')
        table=managed_table(ctx,body.get('table_id'))
        name=body.get('name','')
        if not isinstance(name,str) or not 1<=len(name.strip())<=120:raise ValidationError('请输入外链名称')
        expires=body.get('expires_at')
        if expires:
            if not isinstance(expires,str):raise ValidationError('有效期无效')
            expires=parse_datetime(expires)
            if not expires or timezone.is_naive(expires) or expires<=timezone.now():raise ValidationError('有效期须为未来日期时间')
        else:expires=None
        fields_for(table)
        link=FormCollectionLink(table=table,created_by=ctx.user,name=name.strip(),expires_at=expires)
        publisher(link);link.save()
    return payload(link)


def active_link(token, lock=False):
    rows=FormCollectionLink.objects.select_related('table__project','created_by')
    if lock:rows=rows.select_for_update()
    link=rows.get(token=token)
    if not link.enabled or link.expires_at and link.expires_at<=timezone.now():raise PermissionDenied('外链已停用或到期')
    publisher(link)
    if link.table.schema_busy:raise ValidationError('表单正在更新，请稍后重试')
    return link


def describe(token):
    link=active_link(token);table=link.table
    fields=[]
    for field in fields_for(table):
        public={key:field[key] for key in ('key','label','type','required','options','layout','initial','visible_if','required_if') if key in field}
        public['multiline']=field.get('control')=='listing.multiline'
        if field['type']=='dictionary':
            from .directory import dictionary
            public['options']=[{'title':item['label'],'value':item['key']} for item in dictionary(table.project,field['dictionary']).items if item['active']]
        fields.append(public)
    presentation=getattr(table,'presentation',None)
    return {'name':link.name,'form_name':table.name,'schemaRevision':table.revision,'fields':fields,
            'layout':[node for node in presentation.layout if node['type'] != 'detail'] if presentation else [],'description':presentation.description if presentation else ''}


@transaction.atomic
def submit(token, body):
    if not isinstance(body,dict) or set(body)-{'schemaRevision','values','request_key'}:raise ValidationError('提交格式无效')
    link=active_link(token,lock=True)
    try:key=UUID(str(body.get('request_key','')))
    except (ValueError,TypeError,AttributeError):raise ValidationError('提交标识无效')
    if FormCollectionSubmission.objects.filter(link=link,request_key=key).exists():return {'submitted':True}
    now=timezone.now()
    if not link.window_started_at or link.window_started_at<=now-timedelta(minutes=1):link.window_started_at=now;link.window_count=0
    if link.window_count>=getattr(settings,'PUBLIC_FORM_SUBMISSIONS_PER_MINUTE',120):raise ValidationError('提交较频繁，请稍后重试')
    allowed={field['key'] for field in fields_for(link.table)}
    values=body.get('values')
    if not isinstance(values,dict) or set(values)-allowed:raise ValidationError('提交包含不支持的字段')
    result=data.write(publisher(link),link.table_id,{'values':values,'schemaRevision':body.get('schemaRevision')})
    FormCollectionSubmission.objects.create(link=link,request_key=key,row_id=result['id'])
    link.submission_count+=1;link.window_count+=1
    link.save(update_fields=['submission_count','window_count','window_started_at'])
    return {'submitted':True}
