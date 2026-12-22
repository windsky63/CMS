"""Simple access: existing application roles plus table ownership/read-write sharing."""
from .form_access import resolve

ACTION_CODES = {'read':'form.view','create':'form.record.create','update':'form.record.edit',
                'delete':'form.record.delete','restore':'form.record.edit','purge':'form.record.delete'}


def authorize(project, actor, table, action='read'):
    resolve(project,table.pk,write=action!='read')
    if actor is not None:
        from .role_access import require
        require(actor,project,ACTION_CODES[action],table)


def readable_fields(project,actor,table,action='read'):
    authorize(project,actor,table,action)
    return {field['key'] for field in table.fields}


queryable_fields=readable_fields


def row_fields(project,actor,table,row):
    return readable_fields(project,actor,table)


def scoped_rows(project,actor,table,action='read',include_deleted=False):
    from pipecloud.models import BusinessTableRow
    authorize(project,actor,table,action)
    return (BusinessTableRow.all_objects if include_deleted else BusinessTableRow.objects).filter(table=table)


def check_write(project,actor,table,values,previous=None,row=None):
    authorize(project,actor,table,'update' if row else 'create')
