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
        table=resolve(ctx.project,widget['table_id']);schemas[str(table.pk)]=table.revision
        if widget['query'].get('related_group'):
            source=widget['query']['related_group']['source'];reference=next(field['reference'] for field in table.fields if field['key']==source)
            target=resolve(ctx.project,int(reference['table'].split(':')[1]));schemas[str(target.pk)]=target.revision
    return {'revision':boards.read(ctx)['revision'],'schemas':schemas,'widgets':widgets}


def write(ctx,arguments,baseline):return boards.save(ctx,{'revision':baseline['revision'],'widgets':arguments['widgets']})
