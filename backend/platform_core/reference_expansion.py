"""Batch only the referenced, authorized target records needed by the current page."""
from platform_core.role_access import permission_read
from django.core.exceptions import PermissionDenied,ValidationError
from django.db.models import BooleanField,Case,Value,When
from pipecloud.models import BusinessTableKey
from pipecloud.services import business_tables as forms
from . import data_access


def _referenced_rows(context,target,key,values,*,preserve_comparison=False):
    if key not in {field['key'] for field in target['fields']}:raise PermissionDenied('关联字段不可访问')
    accessible=data_access.scoped_rows(context.project,context.actor,target['table'])
    matches=BusinessTableKey.objects.filter(table=target['table'],field=key,value__in=values,row__in=accessible).select_related('row__platform_metadata')
    if not preserve_comparison:return {item.value:item.row for item in matches}
    # Legacy lookups compare through MySQL's collation, including case and accents.
    # Ask the database which requested keys match rather than comparing strings in Python.
    requested=sorted(values)
    matches=matches.annotate(**{f'_reference_match_{index}':Case(When(value=value,then=Value(True)),default=Value(False),output_field=BooleanField())
                               for index,value in enumerate(requested)})
    result={}
    for item in matches:
        for index,value in enumerate(requested):
            if getattr(item,f'_reference_match_{index}'):result[value]=item.row
    return result


@permission_read()
def legacy_links(context,table,row,visible):
    """Preserve the legacy single-record links response while grouping CMS target reads."""
    entries=[];targets={};readable={};groups={};matches={};builtins={}
    for field in table.fields:
        reference=field.get('reference');value=row.values.get(field['key'])
        if field['key'] not in visible or not reference or value is None:continue
        entries.append((field,reference,value));name=reference['table']
        if name not in targets:
            try:targets[name]=forms.target_descriptor(context.project,name)
            except forms.TableError as exc:targets[name]=exc
        target=targets[name]
        if isinstance(target,forms.TableError):continue
        if 'table' in target:
            if name not in readable:readable[name]=data_access.readable_fields(context.project,context.actor,target['table'])
            groups.setdefault((name,reference['field']),set()).add(forms.key_value(value))
    for (name,key),values in groups.items():
        matches[name,key]=_referenced_rows(context,targets[name],key,values,preserve_comparison=True)
    linked=[]
    for field,reference,value in entries:
        name=reference['table'];target=targets[name]
        try:
            if isinstance(target,forms.TableError):raise target
            if 'table' in target:
                record=matches[name,reference['field']].get(forms.key_value(value))
                if record is None:raise forms.TableError(f'“{target["name"]}”中找不到关联键 {value}')
                values={item['label']:record.values.get(item['key']) for item in target['fields'] if item['key'] in readable[name]}
            else:
                identity=(name,type(value),forms.key_value(value))
                if identity not in builtins:
                    records=list(target['query'].filter(**{target['lookup']:value})[:2])
                    builtins[identity]=(records[0] if len(records)==1 else
                                        forms.TableError(f'“{target["name"]}”中关联键 {value}不存在或不唯一'))
                record=builtins[identity]
                if isinstance(record,forms.TableError):raise record
                values={str(item.verbose_name):getattr(record,item.name) for item in target['model']._meta.fields
                        if not item.is_relation and item.name!='id'}
            linked.append({'field':field['label'],'table':target['name'],'key':value,'values':values})
        except forms.TableError as exc:
            linked.append({'field':field['label'],'key':value,'error':str(exc)})
    return linked


@permission_read()
def expand(context,table,rows,records,expansions,queryable):
    groups={};descriptors={};readable={}
    fields={field['key']:field for field in table.fields}
    for expansion in expansions:
        if not isinstance(expansion,dict) or set(expansion)-{'field','fields'} or expansion.get('field') not in queryable:raise PermissionDenied('关联字段不可用')
        field=fields[expansion['field']];reference=field.get('reference')
        if not reference:raise ValidationError('字段未配置关联')
        name=reference['table']
        if name not in descriptors:
            descriptors[name]=forms.target_descriptor(context.project,name)
            if 'table' not in descriptors[name]:raise ValidationError('仅支持 CMS 表单关联展开')
            readable[name]=data_access.readable_fields(context.project,context.actor,descriptors[name]['table'])
        desired=expansion.get('fields',list(readable[name]))
        if not isinstance(desired,list) or any(key not in readable[name] for key in desired):raise PermissionDenied('关联包含不可读取字段')
        identity=(name,reference['field'])
        group=groups.setdefault(identity,{'values':set(),'fields':[]})
        group['fields'].append((field['key'],desired))
        group['values'].update(forms.key_value(row.values[field['key']]) for row in rows if row.values.get(field['key']) is not None)
    for record in records:record['references']={}
    for (name,key),group in groups.items():
        target=descriptors[name]
        if key not in readable[name]:raise PermissionDenied('关联字段不可访问')
        mapped=_referenced_rows(context,target,key,group['values'])
        for row,record in zip(rows,records):
            for source_key,desired in group['fields']:
                value=row.values.get(source_key)
                if value is None:continue
                linked=mapped.get(forms.key_value(value))
                if linked is None:raise forms.TableError(f'“{target["name"]}”中找不到关联键 {value}')
                payload=forms.record_payload(linked)
                payload['values']={key:value for key,value in payload['values'].items() if key in desired}
                record['references'][source_key]=payload
