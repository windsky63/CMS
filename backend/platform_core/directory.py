"""Global organization and dictionaries; application access still comes from roles."""
import re
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from pipecloud.models import BusinessTable
from pipecloud.services.rbac import permissions_for, require_permission
from .pagination import page_number
from .models import Department, ApplicationPerson, Dictionary, DirectoryAudit


def members(project):
    from .models import RoleApplicationAccess, RoleScopePolicy
    scopes = RoleApplicationAccess.objects.filter(project=project)
    legacy = Q(project_roles__project=project) & (Q(project_roles__role_id__in=scopes.values('role_id')) | ~Q(project_roles__role_id__in=RoleScopePolicy.objects.values('role_id')))
    global_roles = Q(account_roles__role_id__in=scopes.values('role_id')) | Q(account_roles__role_id__in=RoleScopePolicy.objects.filter(all_applications=True).values('role_id'))
    return get_user_model().objects.filter(Q(is_superuser=True) | legacy | global_roles, is_active=True).distinct()


def require_read(ctx):
    if not ctx.user.is_authenticated or not ctx.user.is_active:
        raise PermissionDenied('请先登录')


def require_manage(ctx):
    require_read(ctx)
    from .preset_roles import global_allows
    if not global_allows(ctx.user, 'directory.manage'):
        raise PermissionDenied('组织与字典由系统管理员统一维护')


def label(user):
    return user.get_full_name().strip() or user.get_username()


def audit(ctx,kind,item,previous,current):
    DirectoryAudit.objects.create(project_id_value=None,object_id_value=item.pk,kind=kind,actor=ctx.user,previous=previous,current=current)


def department_payload(item):
    return {'id':item.pk,'code':item.code,'name':item.name,'parent_id':item.parent_id,'manager_id':item.manager_id,'revision':item.revision}


def catalog(ctx,page=1,search=''):
    require_read(ctx)
    return _catalog(page,search)


def _catalog(page=1,search=''):
    eligible=get_user_model().objects.filter(is_active=True)
    users=get_user_model().objects.all()
    if search:users=users.filter(Q(username__icontains=search[:120])|Q(first_name__icontains=search[:120])|Q(last_name__icontains=search[:120]))
    total=users.count();page=page_number(page,100);users=list(users.order_by('id')[(page-1)*100:page*100])
    profiles={item.user_id:item for item in ApplicationPerson.objects.filter(user__in=users)}
    active=set(eligible.filter(pk__in=[user.pk for user in users]).values_list('id',flat=True))
    departments=list(Department.objects.order_by('code'))
    manager_ids={item.manager_id for item in departments if item.manager_id}
    manager_names={user.pk:label(user) for user in get_user_model().objects.filter(pk__in=manager_ids)}
    return {'members':[{'id':user.pk,'name':label(user),'username':user.username,'eligible':user.pk in active,
                        'department_id':profiles[user.pk].department_id if user.pk in profiles else None,
                        'revision':profiles[user.pk].revision if user.pk in profiles else 0} for user in users],
            'departments':[{**department_payload(item),'manager_name':manager_names.get(item.manager_id,'')} for item in departments],
            'total':total,'page':page}


def code_and_name(body):
    code=body.get('code');name=body.get('name')
    if not isinstance(code,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]{0,63}',code):raise ValidationError('编码须以字母开头，最多 64 个字母、数字、点、横线或下划线')
    if not isinstance(name,str) or not 1<=len(name.strip())<=120:raise ValidationError('名称须为 1 至 120 个字符')
    return code,name.strip()


def valid_id(value):
    if value is not None and (type(value)is not int or value<1):raise ValidationError('目录对象标识无效')
    return value


@transaction.atomic
def save_department(ctx,body,department_id=None):
    require_manage(ctx)
    list(Department.objects.select_for_update().order_by('pk'))
    item=Department.objects.get(pk=department_id) if department_id else None
    if body.get('revision',0)!=(item.revision if item else 0):raise ValidationError('组织已变化，请刷新')
    code,name=code_and_name(body)
    if item and code!=item.code:raise ValidationError('部门编码不能直接修改')
    if Department.objects.filter(code=code).exclude(pk=department_id).exists():raise ValidationError('部门编码重复')
    parent_id=body.get('parent_id');manager_id=body.get('manager_id')
    valid_id(parent_id);valid_id(manager_id)
    parent=Department.objects.get(pk=parent_id) if parent_id else None
    if manager_id and (not item or manager_id!=item.manager_id) and not get_user_model().objects.filter(pk=manager_id,is_active=True).exists():raise ValidationError('负责人必须是有效系统用户')
    if Department.objects.filter(parent=parent,name=name).exclude(pk=department_id).exists():raise ValidationError('同级部门名称重复')
    parents=dict(Department.objects.values_list('id','parent_id'))
    if not item and len(parents)>=1000:raise ValidationError('最多 1000 个部门')
    previous=department_payload(item) if item else {}
    if item:item.name=name;item.parent=parent;item.manager_id=manager_id;item.revision+=1;item.save()
    else:item=Department.objects.create(code=code,name=name,parent=parent,manager_id=manager_id)
    parents[item.pk]=parent.pk if parent else None
    for node in parents:
        visited=set()
        while node is not None:
            if node in visited or len(visited)>=20:raise ValidationError('部门层级存在循环或超过 20 层')
            visited.add(node);node=parents[node]
    audit(ctx,'department',item,previous,department_payload(item));return item


@transaction.atomic
def delete_department(ctx,department_id,revision):
    require_manage(ctx)
    from .preset_roles import global_allows
    if not global_allows(ctx.user, 'directory.delete'): raise PermissionDenied('没有删除部门的权限')
    list(Department.objects.select_for_update().order_by('pk'))
    item=Department.objects.get(pk=department_id)
    if item.revision!=revision:raise ValidationError('组织已变化')
    if item.children.exists() or item.people.exists():raise ValidationError('部门仍有子部门或成员，请先移出')
    from pipecloud.models import WorkflowDefinition
    def references(nodes):
        return any((node.get('assignee',{}).get('type')=='department_manager' and node['assignee'].get('department_code')==item.code)
                   or references(node.get('children', [])) for node in nodes)
    for definition in WorkflowDefinition.objects.all().only('nodes'):
        if references(definition.nodes):raise ValidationError('部门仍被流程定义引用，请先调整流程')
    audit(ctx,'department',item,department_payload(item),{});item.delete()


@transaction.atomic
def place(ctx,user_id,department_id,revision):
    require_manage(ctx)
    list(Department.objects.select_for_update().order_by('pk'))
    get_user_model().objects.select_for_update().get(pk=user_id)
    valid_id(department_id)
    previous=ApplicationPerson.objects.select_for_update().filter(user_id=user_id).first()
    if revision!=(previous.revision if previous else 0):raise ValidationError('成员归属已变化')
    if not get_user_model().objects.filter(pk=user_id,is_active=True).exists() and not (previous and department_id is None):raise ValidationError('用户不存在或已停用')
    department=Department.objects.get(pk=department_id) if department_id else None
    before={'user_id':user_id,'department_id':previous.department_id,'revision':previous.revision} if previous else {}
    if previous:previous.department=department;previous.revision+=1;previous.save();item=previous
    else:item=ApplicationPerson.objects.create(user_id=user_id,department=department)
    audit(ctx,'person',item,before,{'user_id':user_id,'department_id':item.department_id,'revision':item.revision})
    return item


def dictionary(project,config,lock=False):
    query=Dictionary.objects.select_for_update() if lock else Dictionary.objects
    if config.get('scope') != 'global': raise ValidationError('请选择跨应用公共字典')
    return query.get(code=config['code'])


def picker(ctx,table_id,field_key,search='',page=1,selected=None):
    from .form_access import resolve
    from pipecloud.models import BusinessTableRow
    table=resolve(ctx.project,table_id)
    from .role_access import require
    require(ctx.user, ctx.project, 'form.view', table)
    require_permission(ctx.user,ctx.project,'form.view')
    if table.project_id!=ctx.project.pk:
        resolve(ctx.project,table_id,write=True)
        if not {'form.record.create','form.record.edit'} & permissions_for(ctx.user,ctx.project):raise PermissionDenied('共享表单选人需要写入权限')
    from .registry import field_control
    if not any(field['key']==field_key and (field['type']=='member' or (field_control(field.get('control')) or {}).get('directory')=='people') for field in table.fields):raise ValidationError('人员字段不存在')
    users=members(table.project)
    if search:users=users.filter(Q(username__icontains=search[:120])|Q(first_name__icontains=search[:120])|Q(last_name__icontains=search[:120]))
    total=users.count();page=page_number(page,100)
    result={'members':[{'id':user.pk,'name':label(user),'eligible':True} for user in users.order_by('id')[(page-1)*100:page*100]],'total':total,'page':page,'selected':None}
    if selected:
        selected=int(selected)
        if members(table.project).filter(pk=selected).exists() or BusinessTableRow.all_objects.filter(table=table,**{f'values__{field_key}':selected}).exists():
            user=get_user_model().objects.filter(pk=selected).first()
            if user:result['selected']={'id':user.pk,'name':label(user),'eligible':members(table.project).filter(pk=user.pk).exists()}
    return result


def dictionary_payload(item):
    return {'id':item.pk,'scope':'global','code':item.code,'name':item.name,'items':item.items,'revision':item.revision}


def dictionary_used(item):
    tables=BusinessTable.objects.all()
    config={'scope':'global','code':item.code}
    return any(any(field.get('dictionary')==config for field in table.fields) for table in tables.only('fields').iterator())


@transaction.atomic
def save_dictionary(ctx,body,dictionary_id=None,delete=False):
    require_manage(ctx)
    if body.get('scope', 'global') != 'global': raise ValidationError('字典统一使用跨应用公共范围')
    item=Dictionary.objects.select_for_update().get(pk=dictionary_id) if dictionary_id else None
    if body.get('revision',0)!=(item.revision if item else 0):raise ValidationError('字典已变化，请刷新')
    if delete:
        from .preset_roles import global_allows
        if not global_allows(ctx.user, 'directory.delete'): raise PermissionDenied('没有删除字典的权限')
        if dictionary_used(item):raise ValidationError('字典仍被表单使用，不能删除')
        audit(ctx,'dictionary',item,dictionary_payload(item),{});item.delete();return None
    code,name=code_and_name(body)
    if item and code!=item.code:raise ValidationError('字典编码不能直接修改')
    entries=body.get('items')
    if not isinstance(entries,list) or not 1<=len(entries)<=500:raise ValidationError('字典需要 1 至 500 个选项')
    keys=set();values=[]
    for entry in entries:
        if not isinstance(entry,dict) or set(entry)-{'key','label','active'}:raise ValidationError('字典选项格式无效')
        key=entry.get('key');label_value=entry.get('label');active=entry.get('active',True)
        if not isinstance(key,str) or not 1<=len(key.strip())<=64 or key!=key.strip() or key in keys or not isinstance(label_value,str) or not 1<=len(label_value.strip())<=120 or type(active)is not bool:raise ValidationError('选项值、名称或启用状态无效，选项值不能重复')
        keys.add(key);values.append({'key':key,'label':label_value.strip(),'active':active})
    if item and dictionary_used(item) and not {entry['key'] for entry in item.items}<=keys:raise ValidationError('已被表单使用的字典不能移除选项，可将选项停用')
    previous=dictionary_payload(item) if item else {}
    if item:item.name=name;item.items=values;item.revision+=1;item.save()
    else:
        if Dictionary.objects.filter(code=code).exists():raise ValidationError('字典编码重复')
        item=Dictionary.objects.create(code=code,name=name,items=values)
    audit(ctx,'dictionary',item,previous,dictionary_payload(item));return item


def validate_record(table,values,previous):
    changed={values[field['key']] for field in table.fields if field['type']=='member' and values.get(field['key']) is not None and values.get(field['key'])!=previous.get(field['key'])}
    eligible=set(members(table.project).filter(pk__in=changed).values_list('id',flat=True)) if changed else set()
    dictionaries={}
    for field in table.fields:
        value=values.get(field['key'])
        if value is None or value==previous.get(field['key']):continue
        if field['type']=='member' and value not in eligible:raise ValidationError(f'{field["label"]}必须选择有效应用成员')
        if field['type']=='dictionary':
            key=tuple(sorted(field['dictionary'].items()))
            if key not in dictionaries:dictionaries[key]=dictionary(table.project,field['dictionary'])
            item=dictionaries[key]
            if value not in {entry['key'] for entry in item.items if entry['active']}:raise ValidationError(f'{field["label"]}选项已停用或不存在')
