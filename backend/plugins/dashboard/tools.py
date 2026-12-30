from platform_core.role_access import permission_read
from django.core.exceptions import ValidationError
from django.db import connection
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from .services import boards


PARAMETERS={'type':'object','properties':{'widgets':{'type':'array','items':{'type':'object'},'maxItems':20}},'required':['widgets'],'additionalProperties':False}


def authorize_read(ctx,arguments):
    require_permission(ctx.user,ctx.project,'dashboard.view')
    if arguments:raise ValidationError('此读取工具不接受额外参数')


def read(ctx,arguments):return boards.results(ctx)


@permission_read()
def authorize_write(ctx,arguments):
    require_permission(ctx.user,ctx.project,'dashboard.view');require_permission(ctx.user,ctx.project,'dashboard.edit')
    if set(arguments)!={'widgets'}:raise ValidationError('看板工具只接受 widgets 配置')
    boards.validate(ctx,arguments['widgets'])


def prepare(ctx,arguments):
    if not connection.in_atomic_block:raise ValidationError('看板计划须在事务中准备')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    widgets=boards.validate(ctx,arguments['widgets'])
    from platform_core.form_access import resolve
    schemas={}
    for widget in widgets:
        if widget.get('kind','metric')!='metric':continue
        table=resolve(ctx.project,widget['table_id']);schemas[str(table.pk)]=table.revision
        if widget['query'].get('related_group'):
            source=widget['query']['related_group']['source'];reference=next(field['reference'] for field in table.fields if field['key']==source)
            target=resolve(ctx.project,int(reference['table'].split(':')[1]));schemas[str(target.pk)]=target.revision
    return {'revision':boards.read(ctx)['revision'],'schemas':schemas,'widgets':widgets}


def write(ctx,arguments,baseline):return boards.save(ctx,{'revision':baseline['revision'],'widgets':arguments['widgets']})


@permission_read()
def page_arguments(ctx,arguments,*,require_new=True):
    import re
    from copy import deepcopy
    from pipecloud.models import ApplicationMenu
    from platform_core.application_menus import flatten
    from platform_core.role_access import require
    require(ctx.user,ctx.project,'form.design',whole=True)
    for code in ('project.view','dashboard.view','dashboard.edit','dashboard.pages'):
        require_permission(ctx.user,ctx.project,code)
    if set(arguments)!={'page_id','name','widgets'}:raise ValidationError('看板页面参数无效')
    key=arguments['page_id'];name=arguments['name']
    if not isinstance(key,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,23}',key) or not isinstance(name,str) or not 1<=len(name.strip())<=120:raise ValidationError('看板页面名称或标识无效')
    menu=ApplicationMenu.objects.filter(project=ctx.project).first()
    if require_new and menu and any(node['id']==key for node in flatten(menu.nodes)):raise ValidationError('菜单中已有此标识，请使用新页面标识')
    widgets=deepcopy(arguments['widgets'])
    if not isinstance(widgets,list):raise ValidationError('看板组件须为列表')
    prefix='p'+key.replace('-','_')+'__'
    for widget in widgets:
        if not isinstance(widget,dict) or not isinstance(widget.get('id'),str):raise ValidationError('组件标识无效')
        if not widget['id'].startswith(prefix):widget['id']=prefix+widget['id']
    current=boards.read(ctx)
    combined=boards.validate(ctx,(current['widgets'] if require_new else [])+widgets)
    return {'page_id':key,'name':name.strip(),'widgets':combined,'menu_revision':menu.revision if menu else 0,'board_revision':current['revision']}


def authorize_page(ctx,arguments):page_arguments(ctx,arguments,require_new=False)


def prepare_page(ctx,arguments):
    if not connection.in_atomic_block:raise ValidationError('看板计划须在事务中准备')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    result=page_arguments(ctx,arguments)
    result['sources']=prepare(ctx,{'widgets':result['widgets']})['schemas']
    return result


def write_page(ctx,arguments,baseline):
    from copy import deepcopy
    from pipecloud.models import ApplicationMenu, BusinessTable
    from pipecloud.views.application import validate_menu
    from platform_core.events import publish
    menu=ApplicationMenu.objects.filter(project=ctx.project).first()
    nodes=deepcopy(menu.nodes if menu else [])
    nodes.append({'id':baseline['page_id'],'name':baseline['name'],'kind':'dashboard','icon':'chart'})
    nodes=validate_menu(nodes,set(BusinessTable.objects.filter(project=ctx.project).values_list('pk',flat=True)))
    if menu:
        menu.nodes=nodes;menu.revision+=1;menu.save(update_fields=['nodes','revision'])
    else:menu=ApplicationMenu.objects.create(project=ctx.project,nodes=nodes)
    result=boards.save(ctx,{'revision':baseline['board_revision'],'widgets':baseline['widgets']})
    publish('application.menu_changed',project_id=ctx.project.pk,actor_id=ctx.user.pk,revision=menu.revision)
    return {'page_id':baseline['page_id'],'entry_path':f'/apps/{ctx.project.pk}?page={baseline["page_id"]}','revision':result['revision']}
