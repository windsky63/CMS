import math
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pipecloud.models import Project, BusinessTable, BusinessTableRow, WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowEvent
from pipecloud.services.rbac import require_permission, permissions_for
from platform_core.events import publish as emit

def members(p):
    from platform_core.directory import members as application_members
    return application_members(p)

def diagram_point(value):
    if not isinstance(value, dict) or set(value) != {'x', 'y'}:
        raise ValidationError('画布坐标无效')
    if any(type(number) not in (int, float) or not math.isfinite(number) or abs(number)>10000 for number in value.values()):
        raise ValidationError('画布坐标超出范围')
    return {key: round(value[key], 2) for key in ('x', 'y')}


def validate_nodes(p,nodes,starter=None,table=None,publisher=None,_depth=0,_budget=None):
    if _depth>3: raise ValidationError('子流程最多支持三层嵌套')
    if _budget is None: _budget=[0]
    if not isinstance(nodes,list) or not 1<=len(nodes)<=20:raise ValidationError('请配置1至20个节点')
    allowed=set(members(p).values_list('id',flat=True));result=[]
    for n in nodes:
        if not isinstance(n,dict):raise ValidationError('节点格式无效')
        _budget[0]+=1
        if _budget[0]>60: raise ValidationError('流程总节点不能超过60个')
        name,users=n.get('name'),n.get('users')
        if n.get('kind') in ('subprocess','join'):
            if not isinstance(name,str) or not name.strip() or len(name)>120: raise ValidationError('节点名称无效')
            children=n.get('children')
            if n['kind']=='join' and (not isinstance(children,list) or not 2<=len(children)<=10 or any(not isinstance(child,dict) or child.get('kind')!='approval' for child in children)):
                raise ValidationError('汇合点须配置2至10个并行审批节点')
            children=validate_nodes(p,children,starter,table,publisher,_depth+1,_budget)
            item={'name':name.strip(),'kind':n['kind'],'children':children}
            if 'diagram' in n: item['diagram']=diagram_point(n['diagram'])
            if 'canvas' in n:
                if result or not isinstance(n['canvas'],dict) or set(n['canvas'])!={'start','end'}: raise ValidationError('起止节点布局无效')
                item['canvas']={key:diagram_point(n['canvas'][key]) for key in ('start','end')}
            result.append(item)
            continue
        assignee=n.get('assignee',{'type':'users'})
        if not isinstance(assignee,dict) or set(assignee)-{'type','department_code'} or assignee.get('type') not in {'users','department_manager','starter_manager'}:raise ValidationError('节点选人规则无效')
        if assignee['type']!='users':
            from platform_core.models import Department,ApplicationPerson
            department=None
            if assignee['type']=='department_manager':
                code=assignee.get('department_code')
                if not isinstance(code,str):raise ValidationError('请选择部门')
                department=Department.objects.filter(project=p,code=code).first()
                if not department:raise ValidationError('审批部门不存在')
                assignee={**assignee,'department_code':department.code}
            elif starter:
                person=ApplicationPerson.objects.select_related('department').filter(project=p,user=starter).first()
                department=person.department if person else None
                if not department:raise ValidationError('发起人尚未分配部门')
            if department:
                if department.manager_id not in allowed:raise ValidationError('部门负责人未设置、已停用或不属于应用')
                users=[department.manager_id]
            else:users=[]
        if not isinstance(name,str) or not name.strip() or len(name)>120:raise ValidationError('节点名称无效')
        if not isinstance(users,list) or (not users and not (assignee['type']=='starter_manager' and starter is None)) or len(users)>50 or any(type(u)is not int or u not in allowed for u in users):raise ValidationError('节点人员必须是有效应用成员')
        if n.get('kind') not in ('approval','cc') or n.get('mode') not in ('all','any'):raise ValidationError('节点规则无效')
        result.append(dict(name=name.strip(),users=list(dict.fromkeys(users)),kind=n['kind'],mode=n['mode']))
        if 'diagram' in n: result[-1]['diagram'] = diagram_point(n['diagram'])
        if 'canvas' in n:
            if len(result) != 1 or not isinstance(n['canvas'], dict) or set(n['canvas']) != {'start','end'}:
                raise ValidationError('起止节点布局无效')
            result[-1]['canvas'] = {key:diagram_point(n['canvas'][key]) for key in ('start','end')}
        if assignee['type']!='users':result[-1]['assignee']=assignee
        if table:
            from .rules import validate
            result[-1].update(validate(table,n,publisher))
    if not any(n['kind'] in ('approval','subprocess','join') for n in result):raise ValidationError('至少需要一个审批节点')
    return result

@transaction.atomic
def publish(p,u,b):
    require_permission(u,p,'workflow.design');Project.objects.select_for_update().get(pk=p.pk)
    table=BusinessTable.objects.get(pk=b.get('table_id'),project=p)
    from platform_core.role_access import require
    require(u,p,'workflow.design',table)
    nodes=validate_nodes(p,b.get('nodes'),table=table,publisher=u);name=b.get('name')
    if not isinstance(name,str) or not name.strip() or len(name)>120:raise ValidationError('流程名称无效')
    d=WorkflowDefinition.objects.filter(table=table).first()
    if d:
        if b.get('version')!=d.version:raise ValidationError('流程已更新')
        d.version+=1
    else:d=WorkflowDefinition(table=table)
    if type(b.get('enabled',True))is not bool:raise ValidationError('启用状态无效')
    d.name,d.nodes,d.enabled=name.strip(),nodes,b.get('enabled',True);d.save();return d

def compile_nodes(nodes):
    result=[]
    def visit(items,prefix=''):
        for node in items:
            if node['kind']=='subprocess':
                visit(node['children'],prefix+node['name']+' / ')
            elif node['kind']=='join':
                group='join-'+str(len(result))
                for child in node['children']:
                    result.append({**child,'name':(prefix+node['name']+' / '+child['name'])[:120],'parallel_group':group})
            else:
                result.append({**node,'name':(prefix+node['name'])[:120]})
    visit(nodes)
    return result


def stage_end(i):
    end=i.position+1
    group=i.nodes[i.position].get('parallel_group')
    if group:
        while end<len(i.nodes) and i.nodes[end].get('parallel_group')==group: end+=1
    return end


def active_positions(i):
    return range(i.position,stage_end(i)) if i.status=='running' and i.position<len(i.nodes) else []


def advance(i):
    from .rules import matches
    from datetime import timedelta
    while i.position<len(i.nodes):
        end=stage_end(i)
        waiting=False
        for position in range(i.position,end):
            node=i.nodes[position]
            if not matches(node,i.snapshot): continue
            deadline=timezone.now()+timedelta(hours=node['timeout_hours']) if node.get('timeout_hours') else None
            WorkflowTask.objects.bulk_create([WorkflowTask(instance=i,user_id=user,position=position,kind=node['kind'],due_at=deadline) for user in node['users']])
            waiting |= node['kind']=='approval'
        if waiting:return
        i.position=end
    i.status='approved'

@transaction.atomic
def start(p,u,b):
    require_permission(u,p,'workflow.start');require_permission(u,p,'form.view');Project.objects.select_for_update().get(pk=p.pk)
    row=BusinessTableRow.objects.select_related('table').get(pk=b.get('row_id'),table__project=p);d=WorkflowDefinition.objects.get(table=row.table,enabled=True)
    from platform_core.role_access import require
    require(u,p,'workflow.start',row.table)
    require(u,p,'form.view',row.table)
    if row.revision!=b.get('row_revision'):raise ValidationError('业务记录已更新')
    if WorkflowInstance.objects.filter(row=row,status__in=['running','approved']).exists():raise ValidationError('记录已有审批中或通过流程')
    nodes=compile_nodes(validate_nodes(p,d.nodes,starter=u,table=row.table));title=b.get('title') or f'{d.name} · #{row.pk}'
    from .rules import matches
    snapshot=dict(table=row.table.name,fields=row.table.fields,values=row.values,revision=row.revision)
    if not any(node['kind']=='approval' and matches(node,snapshot) for node in nodes):raise ValidationError('没有适用的审批节点，拒绝自动通过')
    if not isinstance(title,str) or len(title)>200:raise ValidationError('标题无效')
    i=WorkflowInstance.objects.create(definition=d,row=row,starter=u,title=title,nodes=nodes,definition_version=d.version,snapshot=dict(table=row.table.name,fields=row.table.fields,values=row.values,revision=row.revision))
    WorkflowEvent.objects.create(instance=i,actor=u,action='start');advance(i);i.save();emit_change(i);return i

def visible(p,u):
    q=WorkflowInstance.objects.filter(row__table__project=p)
    from platform_core.form_access import accessible
    q=q.filter(row__table__in=accessible(p,u))
    from platform_core.role_access import allows
    managed = [table.pk for table in accessible(p,u) if allows(u,p,'workflow.manage',table)]
    return q.filter(Q(row__table_id__in=managed)|Q(starter=u)|Q(tasks__user=u)).distinct()

@transaction.atomic
def act(p,u,instance_id,b):
    Project.objects.select_for_update().get(pk=p.pk);i=visible(p,u).get(pk=instance_id)
    if b.get('revision')!=i.revision:raise ValidationError('流程已更新')
    action,comment=b.get('action'),b.get('comment','');node_name=''
    if not isinstance(comment,str) or len(comment)>2000:raise ValidationError('意见最多2000字')
    if action=='read':
        tasks=i.tasks.filter(user=u,kind='cc',status='pending')
        if not tasks.exists():raise PermissionDenied('没有待阅任务')
        tasks.update(status='read',completed_at=timezone.now())
    else:
        if i.status!='running':raise ValidationError('流程已结束')
        if action=='withdraw':
            if i.starter_id!=u.pk:raise PermissionDenied('仅发起人可撤回')
            i.status='withdrawn'
        elif action in ('approve','reject'):
            query=i.tasks.filter(user=u,position__in=active_positions(i),kind='approval',status='pending')
            if 'task_id' in b: query=query.filter(pk=b['task_id'])
            task=query.order_by('position','id').first()
            if not task:raise PermissionDenied('您不是当前待办人')
            if action=='reject' and not comment.strip():raise ValidationError('请填写驳回原因')
            n=i.nodes[task.position];node_name=n['name'];task.status='approved' if action=='approve' else 'rejected';task.completed_at=timezone.now();task.save()
            pending=i.tasks.filter(position=task.position,kind='approval',status='pending')
            if action=='reject':i.status='rejected'
            elif n['mode']=='any' or not pending.exists():
                from .rules import writeback
                writeback(i,n)
                pending.update(status='cancelled',completed_at=timezone.now())
                if not i.tasks.filter(position__in=active_positions(i),kind='approval',status='pending').exists():
                    i.position=stage_end(i)
                    advance(i)
        else:raise ValidationError('不支持的操作')
        if i.status!='running':i.tasks.filter(kind='approval',status='pending').update(status='cancelled',completed_at=timezone.now())
    i.revision+=1;i.save();WorkflowEvent.objects.create(instance=i,actor=u,action=action,node_name=node_name,comment=comment.strip());emit_change(i);return i

def payload(i,u,detail=False):
    result=dict(id=i.pk,title=i.title,status=i.status,revision=i.revision,starter=i.starter.username,created_at=i.created_at.isoformat(),node=i.nodes[i.position]['name'] if i.status=='running' else '',canWithdraw=i.status=='running' and i.starter_id==u.pk,canApprove=i.status=='running' and i.tasks.filter(user=u,position__in=active_positions(i),kind='approval',status='pending').exists(),canRead=i.tasks.filter(user=u,kind='cc',status='pending').exists())
    result['pending_tasks']=[{'id':task.pk,'name':i.nodes[task.position]['name']} for task in i.tasks.filter(
        user=u,position__in=active_positions(i),kind='approval',status='pending').order_by('position','id')]
    if detail:result.update(snapshot=i.snapshot,nodes=i.nodes,definition_version=i.definition_version,tasks=list(i.tasks.values('id','user__username','position','kind','status','due_at','reminded_at')),events=list(i.events.order_by('id').values('actor__username','action','node_name','comment','created_at')))
    return result


def emit_change(instance):
    from plugins.approval.api import notification_snapshot
    emit('approval.changed', instance_id=instance.pk, revision=instance.revision, snapshot=notification_snapshot(instance.pk))
