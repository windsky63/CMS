"""Batch only the referenced, authorized target records needed by the current page."""
from django.core.exceptions import PermissionDenied,ValidationError
from pipecloud.models import BusinessTableKey
from pipecloud.services import business_tables as forms
from . import data_access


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
        target=descriptors[name];target_table=target['table']
        if key not in readable[name]:raise PermissionDenied('关联字段不可访问')
        accessible=data_access.scoped_rows(context.project,context.actor,target_table)
        matches=BusinessTableKey.objects.filter(table=target_table,field=key,value__in=group['values'],row__in=accessible).select_related('row__platform_metadata')
        mapped={item.value:item.row for item in matches}
        for row,record in zip(rows,records):
            for source_key,desired in group['fields']:
                value=row.values.get(source_key)
                if value is None:continue
                linked=mapped.get(forms.key_value(value))
                if linked is None:raise forms.TableError(f'“{target["name"]}”中找不到关联键 {value}')
                payload=forms.record_payload(linked)
                payload['values']={key:value for key,value in payload['values'].items() if key in desired}
                record['references'][source_key]=payload
