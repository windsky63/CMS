"""Declarative, additive plugin provisioning using stable form roles."""
import copy
import json
import re
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection,transaction
from pipecloud.models import Project,BusinessTable,AccessRole,ApplicationMenu,FormPresentation
from pipecloud.services import business_tables as forms
from .models import PackFormBinding


def form_order(dependencies):
    """Resolve stable role IDs before issuing any DDL."""
    ordered, visiting, done = [], set(), set()

    def visit(role):
        if role in done:
            return
        if role in visiting or role not in dependencies:
            raise ValidationError('表单关联缺失或循环')
        visiting.add(role)
        for target in dependencies[role]:
            visit(target)
        visiting.remove(role)
        done.add(role)
        ordered.append(role)

    for role in dependencies:
        visit(role)
    return ordered


def load(plugin):
    root=(settings.BASE_DIR/'initial_data'/plugin.id).resolve()
    path=(root/plugin.data_pack).resolve()
    if path.parent!=root or not re.fullmatch(r'v[1-9][0-9]*\.json',plugin.data_pack):raise ValidationError('数据包路径无效')
    try:
        with path.open(encoding='utf-8') as stream:pack=json.load(stream)
    except (OSError,ValueError) as exc:raise ValidationError('插件数据包不可读取') from exc
    if not isinstance(pack,dict) or set(pack)-{'version','forms','roles','menu'} or type(pack.get('version'))is not int or pack['version']!=plugin.application_init_version or plugin.data_pack!=f'v{pack["version"]}.json':raise ValidationError('数据包版本或结构无效')
    definitions=pack.get('forms',[])
    if not isinstance(definitions,list) or not 1<=len(definitions)<=100:raise ValidationError('数据包需要 1 至 100 个表单')
    known={}
    for spec in definitions:
        if not isinstance(spec,dict) or set(spec)-{'role','name','fields','description','title_field'} or not isinstance(spec.get('role'),str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}',spec['role']) or spec['role'] in known:raise ValidationError('数据包表单角色无效或重复')
        if not isinstance(spec.get('name'),str) or not isinstance(spec.get('fields'),list):raise ValidationError('数据包表单定义无效')
        if not isinstance(spec.get('description',''),str) or len(spec.get('description',''))>2000 or not isinstance(spec.get('title_field',''),str) or spec.get('title_field') and spec['title_field'] not in {field.get('key') for field in spec['fields'] if isinstance(field,dict)}:raise ValidationError('表单展示配置无效')
        known[spec['role']]=spec
    dependencies = {role: [] for role in known}
    for role, spec in known.items():
        for field in spec['fields']:
            if not isinstance(field, dict):
                raise ValidationError('数据包字段无效')
            reference = field.get('reference')
            if reference:
                if (not isinstance(reference, dict) or set(reference) != {'role', 'field'}
                        or not isinstance(reference['role'], str) or not isinstance(reference['field'], str)):
                    raise ValidationError('数据包关联须使用稳定表单角色')
                dependencies[role].append(reference['role'])
    ordered = [known[role] for role in form_order(dependencies)]
    roles=pack.get('roles',[])
    from pipecloud.services.rbac import PERMISSIONS
    if not isinstance(roles,list) or len(roles)>30:raise ValidationError('角色模板格式无效')
    seen=set()
    for role in roles:
        if not isinstance(role,dict) or set(role)!={'key','name','permissions'} or not isinstance(role['key'],str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',role['key']) or role['key'] in seen or not isinstance(role['name'],str) or not 1<=len(role['name'])<=80 or not isinstance(role['permissions'],list) or any(not isinstance(code,str) or code not in PERMISSIONS for code in role['permissions']):raise ValidationError('角色模板或权限无效')
        seen.add(role['key'])
    menu=pack.get('menu',list(known))
    if not isinstance(menu,list) or any(not isinstance(role,str) or role not in known for role in menu) or len(set(menu))!=len(menu):raise ValidationError('菜单角色无效或重复')
    return pack,ordered


def binding(project,plugin_id,role):
    # Consumers still use DataContext for every operation; this is only role resolution.
    return PackFormBinding.objects.select_related('table').get(project=project,plugin_id=plugin_id,role=role).table


def initialize(plugin,project):
    if connection.in_atomic_block:raise ValidationError('数据包初始化必须在 DDL 外层事务之外')
    pack,ordered=load(plugin)
    for spec in ordered:
        fields=copy.deepcopy(spec['fields'])
        for field in fields:
            if field.get('reference'):
                reference=field['reference'];target=binding(project,plugin.id,reference['role'])
                field['reference']={'table':f'custom:{target.pk}','field':reference['field']}
        current=PackFormBinding.objects.filter(project=project,plugin_id=plugin.id,role=spec['role']).select_related('table').first()
        expected=forms.validate_fields(project,fields,current.table if current else None)
        if current:
            # Never rewrite a user's structure or silently claim an upgrade applied.
            actual={field['key']:field for field in current.table.fields}
            if any(field['key'] not in actual or any(actual[field['key']].get(key)!=field.get(key) for key in ('type','required','unique','reference','dictionary','lookup','options')) for field in expected):raise ValidationError(f'角色 {spec["role"]} 结构不同，请先执行明确结构升级计划')
            continue
        table=BusinessTable.objects.filter(project=project,name=spec['name']).first()
        if table:
            actual={field['key']:field for field in table.fields}
            if any(actual.get(field['key'])!=field for field in expected):raise ValidationError('同名表结构不同，拒绝接管')
        else:table=forms.save_definition(project,{'name':spec['name'],'fields':fields})
        with transaction.atomic():
            Project.objects.select_for_update().get(pk=project.pk)
            PackFormBinding.objects.get_or_create(project=project,plugin_id=plugin.id,role=spec['role'],defaults={'table':table})
            FormPresentation.objects.get_or_create(table=table,defaults={'columns':[field['key'] for field in fields],'description':spec.get('description',''),'title_field':spec.get('title_field','')})
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=project.pk)
        nodes=[{'id':f'{plugin.id}-{role}','kind':'form','name':binding(project,plugin.id,role).name,'table_id':binding(project,plugin.id,role).pk} for role in pack.get('menu',[spec['role'] for spec in ordered])]
        ApplicationMenu.objects.get_or_create(project=project,defaults={'nodes':nodes})
        for role in pack.get('roles',[]):
            name=f'{plugin.id}:{role["key"]}'
            AccessRole.objects.get_or_create(name=name,defaults={'permissions':role['permissions']})
