"""Saved metric widgets backed by the public typed form query service."""
import copy
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core.data import DataContext,query
from platform_core.models import PluginConfiguration,ConfigurationAudit


def metric_query(ctx,table_id,spec):
    context=DataContext(ctx.user,ctx.project,'dashboard')
    if spec.get('related_group'):
        from platform_core.relational_query import aggregate
        return aggregate(context,table_id,spec)
    return query(context,table_id,spec)


def read(ctx):
    require_permission(ctx.user,ctx.project,'dashboard.view')
    item=PluginConfiguration.objects.filter(project=ctx.project,plugin_id='dashboard').first()
    return {'revision':item.revision if item else 0,'widgets':copy.deepcopy(item.values.get('widgets',[])) if item else []}


@transaction.atomic
def delete_page(ctx, node):
    require_permission(ctx.user, ctx.project, 'dashboard.edit')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    config = PluginConfiguration.objects.filter(project=ctx.project, plugin_id='dashboard').first()
    if not config:
        return
    prefix = 'p' + node['id'].replace('-', '_') + '__'
    widgets = config.values.get('widgets', [])
    remaining = [widget for widget in widgets if not widget['id'].startswith(prefix)]
    if len(remaining) == len(widgets):
        return
    before = {'values':copy.deepcopy(config.values), 'revision':config.revision, 'version':config.version}
    config.values = {**config.values, 'widgets':remaining}
    config.revision += 1
    config.save()
    ConfigurationAudit.objects.create(configuration=config, actor=ctx.user, previous=before,
        current={'values':config.values, 'revision':config.revision, 'version':config.version})


def validate(ctx,widgets):
    if not isinstance(widgets,list) or len(widgets)>20:raise ValidationError('看板最多 20 个组件')
    seen=set();result=[]
    for widget in widgets:
        if not isinstance(widget,dict) or set(widget)-{'id','title','table_id','query','chart'}:raise ValidationError('组件配置无效')
        key=widget.get('id');title=widget.get('title');spec=widget.get('query')
        if not isinstance(key,str) or not key.isidentifier() or len(key)>64 or key in seen or not isinstance(title,str) or not 1<=len(title.strip())<=120 or type(widget.get('table_id'))is not int:raise ValidationError('组件名称或来源无效')
        if widget.get('chart','table') not in {'table','bar','line','pie'} or not isinstance(spec,dict) or set(spec)-{'filter','group_by','metrics','related_group'} or not spec.get('metrics'):raise ValidationError('指标配置无效')
        metric_query(ctx,widget['table_id'],spec)
        seen.add(key);result.append({**widget,'title':title.strip(),'chart':widget.get('chart','table')})
    return result


@transaction.atomic
def save(ctx,body,restore=False):
    require_permission(ctx.user,ctx.project,'dashboard.edit')
    if restore:require_permission(ctx.user,ctx.project,'dashboard.restore')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    config=PluginConfiguration.objects.filter(project=ctx.project,plugin_id='dashboard').first()
    if body.get('revision')!=(config.revision if config else 0):raise ValidationError('看板版本已变化，请刷新')
    if restore:
        if not config:raise ValidationError('看板尚无历史')
        audit=ConfigurationAudit.objects.get(pk=body.get('audit_id'),configuration=config)
        widgets=audit.current.get('values',{}).get('widgets',[])
    else:widgets=body.get('widgets')
    widgets=validate(ctx,widgets)
    before={'values':config.values,'revision':config.revision,'version':config.version} if config else {}
    if config:config.values={**config.values,'widgets':widgets};config.revision+=1;config.save()
    else:config=PluginConfiguration.objects.create(project=ctx.project,plugin_id='dashboard',values={'widgets':widgets})
    ConfigurationAudit.objects.create(configuration=config,actor=ctx.user,previous=before,current={'values':config.values,'revision':config.revision,'version':config.version})
    return read(ctx)


def results(ctx):
    board=read(ctx);values=[]
    for widget in board['widgets']:
        values.append({'id':widget['id'],'result':metric_query(ctx,widget['table_id'],widget['query'])})
    return {**board,'results':values}


def drill(ctx,body):
    board=read(ctx);widget=next((item for item in board['widgets'] if item['id']==body.get('widget_id')),None)
    if not widget:raise ValidationError('看板组件不存在')
    values=body.get('group',{});group=widget['query'].get('group_by',[])
    if widget['query'].get('related_group'):
        from platform_core.relational_query import drill as related_drill
        return related_drill(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],widget['query'],values,body.get('page',1))
    if not isinstance(values,dict) or set(values)!=set(group):raise ValidationError('明细维度与组件不匹配')
    filters=[widget['query'].get('filter',{})]+[{'field':key,'op':'eq','value':value} for key,value in values.items()]
    return query(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],{'filter':{'all':filters},'page':body.get('page',1),'page_size':50})
