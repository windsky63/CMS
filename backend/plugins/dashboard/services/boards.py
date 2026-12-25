"""Saved metric widgets backed by the public typed form query service."""
import copy
from django.core.exceptions import ValidationError, PermissionDenied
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


def iter_widgets(widgets):
    for widget in widgets:
        yield widget
        if widget.get('kind')=='layout':
            yield from iter_widgets([item for item in widget.get('children',[]) if item is not None])


@transaction.atomic
def provision(project, page_id, widgets, *, version=1):
    """Internal initializer contract. Inputs are supplied by trusted plugin code."""
    Project.objects.select_for_update().get(pk=project.pk)
    prefix = 'p' + page_id.replace('-', '_') + '__'
    if any(not widget.get('id', '').startswith(prefix) for widget in widgets):
        raise ValidationError('默认看板组件须属于指定页面')
    config = PluginConfiguration.objects.filter(project=project, plugin_id='dashboard').first()
    current = config.values.get('widgets', []) if config else []
    versions=config.values.get('seed_versions',{}) if config else {}
    if versions.get(page_id,0)>=version:return False
    existing_ids={widget['id'] for widget in iter_widgets(current)}
    owns_page=any(widget['id'].startswith(prefix) for widget in current)
    capacity=max(0,20-sum(1 for _ in iter_widgets(current)))
    additions=[]
    for widget in widgets:
        cost=sum(1 for _ in iter_widgets([widget]))
        if widget['id'] not in existing_ids and (not owns_page or widget.get('kind') in {'text','extension'}) and cost<=capacity:
            additions.append(widget);capacity-=cost
    seed_versions={**versions,page_id:version}
    if config:
        config.values = {**config.values, 'widgets':current + copy.deepcopy(additions),'seed_versions':seed_versions}
        config.revision += 1
        config.save()
    else:
        config = PluginConfiguration.objects.create(project=project,plugin_id='dashboard',values={'widgets':copy.deepcopy(additions),'seed_versions':seed_versions})
    # Trusted first-enable defaults have no acting user. The caller records its
    # provisioning audit; subsequent user edits use save() and ConfigurationAudit.
    return True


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


def validate(ctx,widgets,*,_seen=None,_nested=False):
    if not isinstance(widgets,list) or len(widgets)>20:raise ValidationError('看板最多 20 个组件')
    seen=set() if _seen is None else _seen;result=[]
    for widget in widgets:
        if not isinstance(widget,dict) or set(widget)-{'id','title','table_id','query','chart','kind','content','style','width','height','extension','options','start_row','columns','children','fixed_height'}:raise ValidationError('组件配置无效')
        key=widget.get('id');title=widget.get('title');spec=widget.get('query')
        if not isinstance(key,str) or not key.isidentifier() or len(key)>64 or key in seen or not isinstance(title,str) or not 1<=len(title.strip())<=120:raise ValidationError('组件名称或来源无效')
        seen.add(key)
        if len(seen)>20:raise ValidationError('看板最多 20 个组件，包含布局容器中的组件')
        width=widget.get('width',12);height=widget.get('height',360)
        if type(width)is not int or width not in (3,4,6,8,9,12) or type(height)is not int or not 80<=height<=1200:raise ValidationError('组件尺寸无效')
        if 'start_row' in widget and type(widget['start_row']) is not bool:raise ValidationError('组件换行配置无效')
        if 'fixed_height' in widget and type(widget['fixed_height']) is not bool:raise ValidationError('组件高度模式无效')
        kind=widget.get('kind','metric')
        if kind=='layout':
            if _nested or set(widget)-{'id','title','kind','columns','children','width','height','start_row','fixed_height'}:raise ValidationError('布局容器不支持嵌套或无效参数')
            columns=widget.get('columns');children=widget.get('children')
            if type(columns)is not int or not 1<=columns<=4 or not isinstance(children,list) or len(children)!=columns:raise ValidationError('布局容器须有 1 至 4 列，每列放置一个组件')
            values=iter(validate(ctx,[child for child in children if child is not None],_seen=seen,_nested=True))
            result.append({**widget,'title':title.strip(),'width':width,'height':height,'children':[next(values) if child is not None else None for child in children]});continue
        if {'columns','children'} & set(widget):raise ValidationError('只有布局容器可包含子组件')
        if kind=='text':
            if not isinstance(widget.get('content',''),str) or len(widget.get('content',''))>10000 or widget.get('style','body') not in {'title','subtitle','body','note'}:raise ValidationError('文本组件格式无效')
            if set(widget)-{'id','title','kind','content','style','width','height','start_row','fixed_height'}:raise ValidationError('文本组件配置无效')
            seen.add(key);result.append({**widget,'title':title.strip(),'kind':'text','width':width,'height':height});continue
        if kind=='extension':
            if set(widget)-{'id','title','kind','extension','width','height','options','start_row','fixed_height'}:raise ValidationError('业务组件配置无效')
            if not isinstance(widget.get('options',{}),dict):raise ValidationError('业务组件参数须为对象')
            authorize_panel(ctx,widget)
            seen.add(key);result.append({**widget,'title':title.strip(),'width':width,'height':height});continue
        if kind!='metric' or type(widget.get('table_id'))is not int:raise ValidationError('指标来源无效')
        if widget.get('chart','table') not in {'table','bar','line','pie','metric','horizontal_bar','area','donut'} or not isinstance(spec,dict) or set(spec)-{'filter','group_by','metrics','related_group'} or not spec.get('metrics'):raise ValidationError('指标配置无效')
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
    for widget in iter_widgets(board['widgets']):
        if widget.get('kind') in {'text','layout'}:continue
        if widget.get('kind')=='extension':
            try:authorize_panel(ctx,widget)
            except (ValidationError,PermissionDenied):values.append({'id':widget['id'],'error':'业务组件暂不可用或没有访问权限'})
            continue
        values.append({'id':widget['id'],'result':metric_query(ctx,widget['table_id'],widget['query'])})
    return {**board,'results':values}


def drill(ctx,body):
    board=read(ctx);widget=next((item for item in iter_widgets(board['widgets']) if item['id']==body.get('widget_id')),None)
    if not widget:raise ValidationError('看板组件不存在')
    if widget.get('kind','metric')!='metric':raise ValidationError('此组件不提供指标明细接口')
    values=body.get('group',{});group=widget['query'].get('group_by',[])
    if widget['query'].get('related_group'):
        from platform_core.relational_query import drill as related_drill
        return related_drill(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],widget['query'],values,body.get('page',1))
    if not isinstance(values,dict) or set(values)!=set(group):raise ValidationError('明细维度与组件不匹配')
    filters=[widget['query'].get('filter',{})]+[{'field':key,'op':'eq','value':value} for key,value in values.items()]
    return query(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],{'filter':{'all':filters},'page':body.get('page',1),'page_size':50})


def authorize_panel(ctx,widget):
    from platform_core.registry import installed
    from django.utils.module_loading import import_string
    key=widget.get('extension')
    callback=next((plugin.dashboard_panels[key] for plugin in installed() if key in plugin.dashboard_panels),None)
    if not callback:raise ValidationError('业务看板组件不可用或插件已停用')
    import_string(callback)(ctx,widget.get('options',{}))
