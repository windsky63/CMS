"""Saved metric widgets backed by the public typed form query service."""
import copy
import json
from platform_core.role_access import permission_read
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core.data import DataContext,query
from platform_core.models import PluginConfiguration,ConfigurationAudit


from platform_core.grouping import calculated, group_filter
from platform_core.form_access import resolve
from platform_core.query_language import fields_for


def metric_query(ctx,widget,spec,page=1):
    context=DataContext(ctx.user,ctx.project,'dashboard')
    table_id=widget['table_id']
    if widget.get('chart')=='details':
        columns=widget.get('columns_data')
        if not isinstance(columns,list) or not 1<=len(columns)<=30 or any(not isinstance(k,str) for k in columns):
            raise ValidationError('明细表请选择 1 至 30 个显示字段')
        return query(context,table_id,{'fields':columns,'filter':spec.get('filter',{}),'page':page,'page_size':20})
    group=spec.get('group_by',[])
    periods=widget.get('periods',{})
    if not isinstance(group,list) or not isinstance(periods,dict) or not periods.keys()<=set(group):
        raise ValidationError('时间粒度须匹配分组字段')
    metrics=spec.get('metrics')
    if not isinstance(metrics,list) or not 1<=len(metrics)<=20 or any(not isinstance(m,dict) or 'op' not in m for m in metrics):
        raise ValidationError('指标配置无效')
    visible = [metric for metric in metrics if not metric.get('hidden')]
    if not visible or any(type(m.get('hidden',False)) is not bool for m in metrics):
        raise ValidationError('至少展示一个指标')
    normalized = [{k:v for k,v in m.items() if k!='hidden'} for m in metrics]
    base=[m for m in normalized if m['op']!='calculate']
    if not base:
        raise ValidationError('请添加基础指标')
    if widget.get('chart')=='calendar' and (len(group)!=1 or spec.get('related_group') or periods.get(group[0])!='day'):
        raise ValidationError('日历需要一个按日分组的日期字段')
    if widget.get('chart')=='pivot' and len(group)+bool(spec.get('related_group'))!=2:
        raise ValidationError('透视表需要两个维度')
    if widget.get('chart')=='combo' and len(visible)<2:
        raise ValidationError('双轴图至少需要两个指标')
    if spec.get('related_group'):
        from platform_core.relational_query import aggregate
        result=aggregate(context,table_id,{**spec,'metrics':base},periods=periods)
    else:
        result=query(context,table_id,{**spec,'metrics':base},periods=periods)
    calculated(result,normalized)
    result['metrics']=metrics
    from .presentation import present
    present(widget,result)
    return result


def validate_bindings(widget,table):
    mappings=widget.get('bindings',[])
    if not isinstance(mappings,list) or len(mappings)>10:
        raise ValidationError('每个组件最多映射 10 项筛选')
    fields=fields_for(table)
    seen=set()
    for item in mappings:
        if (not isinstance(item,dict) or set(item)!={'field','op','name'}
                or not isinstance(item['name'],str) or not 1<=len(item['name'].strip())<=40
                or item['name'] in seen or item['name'] in ('__proto__','constructor','prototype')
                or not isinstance(item['field'],str) or item['field'] not in fields
                or fields[item['field']]['type'] in ('json','attachment','member','dictionary')
                or item['op'] not in ('eq','gte','lte','contains')):
            raise ValidationError('全局筛选名称、字段或操作无效')
        kind=fields[item['field']]['type']
        if (item['op']=='contains' and kind!='text') or (item['op'] in ('gte','lte') and kind not in ('number','integer','decimal','money','date','datetime')):
            raise ValidationError('全局筛选方式与字段类型不匹配')
        seen.add(item['name'])
    if widget.get('link') and (not isinstance(widget['link'],str) or widget.get('chart')=='details' or not any(
            item['name']==widget['link'] and item['field'] in widget['query'].get('group_by',[]) for item in mappings)):
        raise ValidationError('联动来源必须映射本表分组字段')


def runtime(board,body):
    filters=body.get('filters',{})
    pages=body.get('pages',{})
    if not isinstance(filters,dict) or len(filters)>200 or not isinstance(pages,dict):
        raise ValidationError('看板运行参数无效')
    link=body.get('link')
    if not link:
        return filters,pages,None
    if not isinstance(link,dict) or set(link)!={'id','value'}:
        raise ValidationError('联动参数无效')
    source=next((w for w in iter_widgets(board['widgets']) if w['id']==link['id'] and w.get('link')),None)
    if not source:
        raise ValidationError('联动来源不可用')
    mapping=next(m for m in source['bindings'] if m['name']==source['link'])
    return filters,pages,(source['id'],source['link'],link['value'],source.get('periods',{}).get(mapping['field']))


def filtered(ctx,widget,filters,link):
    spec=widget['query']
    terms=[]
    for item in widget.get('bindings',[]):
        name=item['name']
        if name in filters and filters[name] not in (None,''):
            terms.append({'field':item['field'],'op':item['op'],'value':filters[name]})
        if link and link[0]!=widget['id'] and name==link[1]:
            field=fields_for(resolve(ctx.project,widget['table_id']))[item['field']]
            terms.append(group_filter(field,link[2],link[3]))
    return {**spec,'filter':{'all':[spec.get('filter',{}),*terms]}} if terms else spec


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


@permission_read()
def validate(ctx,widgets,*,_seen=None,_nested=False):
    if not isinstance(widgets,list) or len(widgets)>20:raise ValidationError('看板最多 20 个组件')
    seen=set() if _seen is None else _seen;result=[]
    for widget in widgets:
        if not isinstance(widget,dict) or set(widget)-{'id','title','table_id','query','chart','kind','content','style','width','height','extension','options','start_row','columns','children','fixed_height','format','periods','bindings','link','columns_data','tabs','display'}:raise ValidationError('组件配置无效')
        key=widget.get('id');title=widget.get('title');spec=widget.get('query')
        if not isinstance(key,str) or not key.isidentifier() or len(key)>64 or key in seen or not isinstance(title,str) or not 1<=len(title.strip())<=120:raise ValidationError('组件名称或来源无效')
        seen.add(key)
        if len(seen)>20:raise ValidationError('看板最多 20 个组件，包含布局容器中的组件')
        width=widget.get('width',12);height=widget.get('height',360)
        if type(width)is not int or width not in (3,4,6,8,9,12) or type(height)is not int or not 80<=height<=1200:raise ValidationError('组件尺寸无效')
        if 'start_row' in widget and type(widget['start_row']) is not bool:raise ValidationError('组件换行配置无效')
        if 'fixed_height' in widget and type(widget['fixed_height']) is not bool:raise ValidationError('组件高度模式无效')
        kind=widget.get('kind','metric')
        if 'tabs' in widget and (kind!='layout' or type(widget['tabs']) is not bool):
            raise ValidationError('标签容器配置无效')
        if kind=='layout':
            if _nested or set(widget)-{'id','title','kind','columns','children','width','height','start_row','fixed_height','tabs'}:raise ValidationError('布局容器不支持嵌套或无效参数')
            columns=widget.get('columns');children=widget.get('children')
            if type(columns)is not int or not 1<=columns<=4 or not isinstance(children,list) or len(children)!=columns:raise ValidationError('布局容器须有 1 至 4 列，每列放置一个组件')
            values=iter(validate(ctx,[child for child in children if child is not None],_seen=seen,_nested=True))
            result.append({**widget,'title':title.strip(),'width':width,'height':height,'children':[next(values) if child is not None else None for child in children]});continue
        if {'columns','children'} & set(widget):raise ValidationError('只有布局容器可包含子组件')
        if kind=='text':
            if not isinstance(widget.get('content',''),str) or len(widget.get('content',''))>10000 or widget.get('style','body') not in {'title','subtitle','body','note','button','image'}:raise ValidationError('文本组件格式无效')
            if widget.get('style')=='button':
                if widget.get('content') not in ('/workflows','/notifications'):
                    if not widget.get('content','').isdigit() or len(widget['content'])>18:
                        raise ValidationError('请选择内部页面')
                    from platform_core.data_access import authorize
                    authorize(ctx.project,ctx.user,resolve(ctx.project,int(widget['content'])))
            if widget.get('style')=='image':
                from platform_core.files import check
                from platform_core.models import StoredFile
                content=widget.get('content','')
                if not content.isdigit() or len(content)>18:
                    raise ValidationError('请选择文件中心的图片')
                image=StoredFile.objects.get(pk=int(content),project=ctx.project)
                check(ctx,image)
                if not image.name.lower().endswith(('.png','.jpg','.jpeg','.gif','.webp')):
                    raise ValidationError('请选择图片文件')
            if set(widget)-{'id','title','kind','content','style','width','height','start_row','fixed_height'}:raise ValidationError('文本组件配置无效')
            seen.add(key);result.append({**widget,'title':title.strip(),'kind':'text','width':width,'height':height});continue
        if kind=='extension':
            if set(widget)-{'id','title','kind','extension','width','height','options','start_row','fixed_height'}:raise ValidationError('业务组件配置无效')
            if not isinstance(widget.get('options',{}),dict):raise ValidationError('业务组件参数须为对象')
            authorize_panel(ctx,widget)
            seen.add(key);result.append({**widget,'title':title.strip(),'width':width,'height':height});continue
        if kind!='metric' or type(widget.get('table_id'))is not int:raise ValidationError('指标来源无效')
        if widget.get('chart','table') not in {'table','bar','line','pie','metric','horizontal_bar','area','donut','pivot','combo','details','stack','ratio','scatter','funnel','progress','gauge','calendar'} or not isinstance(spec,dict) or set(spec)-{'filter','group_by','metrics','related_group'} or not spec.get('metrics'):raise ValidationError('指标配置无效')
        if 'format' in widget:
            fmt = widget['format']
            if (not isinstance(fmt, dict) or set(fmt) != {'digits', 'percent', 'grouping', 'unit'}
                    or type(fmt['digits']) is not int or not 0 <= fmt['digits'] <= 6
                    or type(fmt['percent']) is not bool or type(fmt['grouping']) is not bool
                    or not isinstance(fmt['unit'], str) or len(fmt['unit']) > 16):
                raise ValidationError('指标显示格式无效')
        if 'link' in widget or 'bindings' in widget:
            validate_bindings(widget,resolve(ctx.project,widget['table_id']))
        metric_query(ctx,widget,spec)
        seen.add(key);result.append({**widget,'title':title.strip(),'chart':widget.get('chart','table')})
    return result


@transaction.atomic
def save(ctx,body,restore=False):
    with permission_read():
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


@permission_read()
def results(ctx,body=None):
    board=read(ctx);values=[];queries={}
    filters,pages,link=runtime(board,body or {})
    scope=(body or {}).get('widgets')
    if scope is not None and (not isinstance(scope,list) or len(scope)>20 or any(not isinstance(key,str) for key in scope)):
        raise ValidationError('看板组件范围无效')
    prefix=(body or {}).get('pagePrefix','')
    if not isinstance(prefix,str):
        raise ValidationError('页面标识无效')
    if link:
        source=next(w for w in iter_widgets(board['widgets']) if w['id']==link[0])
        metric_query(ctx,source,source['query'])
    for widget in iter_widgets(board['widgets']):
        if prefix and not widget['id'].startswith(prefix):
            continue
        if widget.get('kind') in {'text','layout'}:continue
        if widget.get('kind')=='extension':
            try:authorize_panel(ctx,widget)
            except (ValidationError,PermissionDenied):values.append({'id':widget['id'],'error':'业务组件暂不可用或没有访问权限'})
            continue
        active=scope is None or widget['id'] in scope
        spec=filtered(ctx,widget,filters if active else {},link if active else None)
        page=pages.get(widget['id'],1)
        key=json.dumps([widget['table_id'],spec,widget.get('periods'),widget.get('columns_data'),widget.get('display'),widget.get('chart') if widget.get('chart') in ('ratio','details','gauge','progress','stack','scatter') else None,page],sort_keys=True)
        if key not in queries:queries[key]=metric_query(ctx,widget,spec,page)
        values.append({'id':widget['id'],'result':copy.deepcopy(queries[key])})
    return {**board,'results':values}


@permission_read()
def drill(ctx,body):
    board=read(ctx);widget=next((item for item in iter_widgets(board['widgets']) if item['id']==body.get('widget_id')),None)
    if not widget:raise ValidationError('看板组件不存在')
    if widget.get('kind','metric')!='metric':raise ValidationError('此组件不提供指标明细接口')
    if widget.get('chart')=='details':
        raise ValidationError('明细表不支持再次钻取')
    filters,_,link=runtime(board,body)
    if link:
        source=next(w for w in iter_widgets(board['widgets']) if w['id']==link[0])
        metric_query(ctx,source,source['query'])
    spec=filtered(ctx,widget,filters,link)
    values=body.get('group',{});group=spec.get('group_by',[])
    if widget['query'].get('related_group'):
        from platform_core.relational_query import drill as related_drill
        return related_drill(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],spec,values,body.get('page',1),periods=widget.get('periods'))
    if body.get('step') is True:
        if not isinstance(values,dict) or len(values)>=len(group) or set(values)!=set(group[:len(values)]):
            raise ValidationError('钻取路径无效')
        fields=fields_for(resolve(ctx.project,widget['table_id']))
        terms=[spec.get('filter',{})]+[group_filter(fields[k],v,widget.get('periods',{}).get(k)) for k,v in values.items()]
        key=group[len(values)]
        periods=widget.get('periods',{})
        level={**widget,'chart':'table','display':{},'periods':{key:periods[key]} if key in periods else {}}
        return metric_query(ctx,level,{**spec,'group_by':[key],'filter':{'all':terms}})
    if not isinstance(values,dict) or set(values)!=set(group):raise ValidationError('明细维度与组件不匹配')
    fields=fields_for(resolve(ctx.project,widget['table_id']))
    filters=[spec.get('filter',{})]+[group_filter(fields[key],value,widget.get('periods',{}).get(key)) for key,value in values.items()]
    return query(DataContext(ctx.user,ctx.project,'dashboard_drill'),widget['table_id'],{'filter':{'all':filters},'page':body.get('page',1),'page_size':50})


def authorize_panel(ctx,widget):
    from platform_core.registry import installed
    from django.utils.module_loading import import_string
    key=widget.get('extension')
    callback=next((plugin.dashboard_panels[key] for plugin in installed() if key in plugin.dashboard_panels),None)
    if not callback:raise ValidationError('业务看板组件不可用或插件已停用')
    import_string(callback)(ctx,widget.get('options',{}))
