"""PipeCloud defaults rendered and edited by the standard application dashboard."""
from platform_core.role_access import permission_read
from copy import deepcopy

from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import ApplicationMenu, Project
from platform_core.application_menus import locate
from plugins.dashboard.api import provision_board
from .models import FormBinding, MenuProvisioningAudit

PAGE_ID = 'pipecloud-dashboard'


@permission_read()
def authorize_panel(ctx,options=None):
    if options:raise ValidationError('此业务面板不接受额外参数')
    from platform_core.applications import require_application
    from pipecloud.services.rbac import require_permission
    require_application(ctx.project,ctx.user,'pipecloud')
    require_permission(ctx.user,ctx.project,'form.view')


@transaction.atomic
def provision(project):
    Project.objects.select_for_update().get(pk=project.pk)
    menu = ApplicationMenu.objects.select_for_update().filter(project=project).first()
    if not menu:
        raise ValidationError('请先初始化 PipeCloud 业务菜单')
    existing = locate(menu.nodes, PAGE_ID)
    if existing:
        if existing[1]['kind'] != 'dashboard':
            raise ValidationError('PipeCloud 看板标识已被其他菜单占用')
    bindings = {binding.role:binding for binding in FormBinding.objects.filter(workspace__project=project)}
    specs = [
        ('initial', '初始化焊口数量', 'InitializationWeldRow', None, None),
        ('welds', '预制焊口数量', 'WeldLibraryRow', None, None),
        ('completed', '已完成焊口', 'WeldLibraryRow', 'completed_flag', True),
        ('arrival', '焊口材料到货状态', 'WeldLibraryRow', 'material_arrival_status', None),
        ('plans', '正式计划分类', 'PlanRecord', 'plan_key', None),
        ('pipes', '管材库存记录', 'PipeMaterialRow', None, None),
        ('fittings', '管件库存记录', 'FittingMaterialRow', None, None),
    ]
    widgets = []
    for key,title,role,field,value in specs:
        binding = bindings.get(role)
        if not binding or binding.table.project_id != project.pk:
            raise ValidationError('PipeCloud 看板来源表单未绑定到当前应用')
        query = {'metrics':[{'name':'value','op':'count'}], 'group_by':[]}
        if field:
            if value is not None:
                query['filter'] = {'field':binding.fields[field],'op':'eq','value':value}
            else:
                query['group_by'] = [binding.fields[field]]
        widgets.append({'id':f'ppipecloud_dashboard__{key}','title':title,'table_id':binding.table_id,
                        'chart':'bar' if query['group_by'] else 'table','query':query})
    defaults=[{'id':'ppipecloud_dashboard__heading','title':'看板标题','kind':'text','content':'施工数据看板','style':'title','width':12,'height':100}]
    defaults.extend({'id':f'ppipecloud_dashboard__panel_{key.replace("-","_")}','title':title,'kind':'extension','extension':f'pipecloud.{key}','width':12,'height':520} for key,title in [('initialization','初始化与焊口统计'),('welding','焊接进度与计划'),('anti-corrosion','防腐进度与计划'),('cutting','下料进度与计划'),('arrival','到货与库存统计')])
    widgets=defaults+widgets
    if existing:
        return provision_board(project,PAGE_ID,widgets,version=2)
    previous = deepcopy(menu.nodes)
    root = locate(menu.nodes, 'pipecloud')
    if not root or root[1]['kind'] != 'group':
        raise ValidationError('PipeCloud 菜单分组不存在')
    root[1]['children'].insert(0, {'id':PAGE_ID,'kind':'dashboard','name':'施工数据看板','icon':'chart'})
    provision_board(project, PAGE_ID, widgets,version=2)
    revision = menu.revision
    menu.revision += 1
    menu.save(update_fields=['nodes','revision'])
    MenuProvisioningAudit.objects.create(project=project,previous=previous,current=menu.nodes,
                                        previous_revision=revision,revision=menu.revision)
    return True
