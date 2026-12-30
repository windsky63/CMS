"""Portable form structure snapshots; application data and authorization are never copied."""
from platform_core.role_access import permission_read
from copy import deepcopy
from functools import wraps
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from pipecloud.models import BusinessTable, FormPresentation
from pipecloud.services import business_tables as forms
from .models import FormTemplate, FormBehavior
from .role_access import require


def scoped(function):
    @wraps(function)
    def wrapped(ctx,*args,**kwargs):
        from .record_context import mutation
        with mutation(ctx.user,ctx.project,source='form_template'):
            return function(ctx,*args,**kwargs)
    return wrapped


def access(ctx, *, whole=False):
    require(ctx.user, ctx.project, 'form.design', whole=whole)


def payload(item, *, detail=False, user=None):
    return {'id':item.pk,'name':item.name,'description':item.description,'revision':item.revision,
            'field_count':len(item.definition['fields']), 'dependencies':item.definition.get('dependencies',[]),
            'can_manage':bool(user and (user.is_superuser or item.created_by_id==user.pk)),
            **({'definition':item.definition} if detail else {})}


def valid_title(title, keys):
    if not isinstance(title,str) or len(title)>64:
        return False
    parts=title.split(',') if title else []
    return len(parts)<=5 and len(parts)==len(set(parts)) and set(parts)<=keys


def presentation(value, fields):
    from .list_views import list_views
    from .form_layout import validate_layout
    if not isinstance(value,dict): raise ValidationError('表单显示设置无效')
    keys={field['key'] for field in fields}
    columns=value.get('columns') or [field['key'] for field in fields]
    title=value.get('title_field',''); description=value.get('description','')
    if not isinstance(columns,list) or any(not isinstance(key,str) or key not in keys for key in columns) or len(set(columns))!=len(columns): raise ValidationError('模板列表字段无效')
    if not valid_title(title, keys) or not isinstance(description,str) or len(description)>2000: raise ValidationError('模板显示设置无效')
    return {'views':list_views(value.get('views', {}), fields),'columns':columns,'title_field':title,'description':description,'layout':validate_layout(value.get('layout', []), fields)}


def portable(project, fields):
    fields=deepcopy(fields); dependencies=[]; targets={}
    for field in fields:
        if field.get('lookup'):
            # Lookup target IDs are derived again from the chosen relation on use.
            field['lookup']={key:field['lookup'][key] for key in ('source','field','live') if key in field['lookup']}
        ref=field.get('reference')
        if not ref: continue
        if ref.get('tree'):
            raise ValidationError('同表父级需要在新表创建后单独设置')
        target=ref['table']
        if target not in targets:
            descriptor=forms.target_descriptor(project,target)
            token=f'template:target_{len(targets)+1}'
            targets[target]=token
            dependencies.append({'key':token,'name':descriptor['name']})
        ref['table']=targets[target]
    return fields,dependencies


def bind(definition, bindings):
    if not isinstance(bindings,dict): raise ValidationError('模板关联映射无效')
    expected={item['key'] for item in definition.get('dependencies',[])}
    if set(bindings)!=expected or any(not isinstance(value,str) or not value for value in bindings.values()):
        raise ValidationError('请为模板中的每个关联选择目标表')
    fields=deepcopy(definition['fields'])
    for field in fields:
        if field.get('reference'): field['reference']['table']=bindings[field['reference']['table']]
    return fields


@transaction.atomic
@scoped
def save(ctx, body):
    access(ctx)
    name=body.get('name'); description=body.get('description','')
    if not isinstance(name,str) or not 1<=len(name.strip())<=120 or not isinstance(description,str) or len(description)>2000: raise ValidationError('请填写有效的模板名称和说明')
    source_id=body.get('source_table_id')
    config={}
    behavior={}
    if source_id is not None:
        if type(source_id) is not int: raise ValidationError('来源表单无效')
        table=BusinessTable.objects.select_for_update().get(pk=source_id,project=ctx.project)
        with permission_read():
            require(ctx.user,ctx.project,'form.design',table)
            require(ctx.user,ctx.project,'form.view',table)
        if table.schema_busy or body.get('source_revision')!=table.revision: raise ValidationError('来源表单已变化，请刷新后保存模板')
        fields=forms.validate_fields(ctx.project,table.fields)
        if body.get('include_rules') is True:
            from .record_rules import validate_behavior
            current_rules=FormBehavior.objects.filter(table=table).first()
            if current_rules:
                behavior=validate_behavior(table,{'formulas':current_rules.formulas,'rules':current_rules.rules})
        current=FormPresentation.objects.filter(table=table).first()
        if current: config={'views':current.views,'columns':current.columns,'description':current.description,'title_field':current.title_field,'layout':current.layout}
    else:
        access(ctx,whole=True)
        fields=forms.validate_fields(ctx.project,body.get('fields'))
        config=body.get('presentation',{})
    config=presentation(config,fields)
    # A child relation targets the original master, never a newly created copy.
    config['layout']=[node for node in config['layout'] if node['type']!='detail']
    fields,dependencies=portable(ctx.project,fields)
    return FormTemplate.objects.create(name=name.strip(),description=description.strip(),created_by=ctx.user,
        definition={'version':1,'fields':fields,'dependencies':dependencies,'presentation':config,**({'behavior':behavior} if behavior else {})})


@transaction.atomic
def remove(ctx, template_id, revision):
    access(ctx)
    item=FormTemplate.objects.select_for_update().get(pk=template_id)
    if not (ctx.user.is_superuser or item.created_by_id==ctx.user.pk): raise PermissionDenied('只能删除自己创建的模板')
    if item.revision!=revision: raise ValidationError('模板已变化，请刷新')
    item.delete()


@scoped
def create_form(ctx, template_id, body):
    access(ctx,whole=True)
    # The immutable snapshot stays valid even if the template is deleted later.
    item=FormTemplate.objects.get(pk=template_id)
    if body.get('template_revision')!=item.revision: raise ValidationError('模板已变化，请刷新后重试')
    fields=forms.validate_fields(ctx.project,bind(item.definition,body.get('bindings',{})))
    config=presentation(item.definition.get('presentation',{}),fields)
    def initialize(table):
        FormPresentation.objects.create(table=table,**config)
        if item.definition.get('behavior'):
            from .record_rules import validate_behavior
            FormBehavior.objects.create(table=table,**validate_behavior(table,item.definition['behavior']))
    return forms.save_definition(ctx.project,{'name':body.get('name'),'fields':fields},
        creation_callback=initialize)
