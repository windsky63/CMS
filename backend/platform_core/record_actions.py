from platform_core.role_access import permission_read
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import Project
from .form_access import resolve
from .data_access import scoped_rows
from .data import receipt
from .models import FormBehavior, RecordMetadata, RecordRevision
from .record_context import mutation
from . import record_lifecycle


@transaction.atomic
def perform(ctx,table_id,body,row_id,action_id,*,source='business_action'):
    ctx.require('form.record.edit');table=resolve(ctx.project,table_id,write=True)
    Project.objects.select_for_update().get(pk=table.project_id)
    row=scoped_rows(ctx.project,ctx.actor,table,'update').get(pk=row_id)
    config=FormBehavior.objects.filter(table=table).first()
    transition=config.transitions.get(action_id) if config else None
    if not transition:raise ValidationError('业务动作未注册')
    with permission_read():
        ctx.require(transition['permission'])
        from .role_access import require
        require(ctx.actor, ctx.project, transition['permission'], table)
    meta,_=RecordMetadata.objects.get_or_create(row=row,defaults={'created_by':ctx.actor})
    if meta.state not in transition['from']:raise ValidationError('当前状态不允许此动作')
    if row.revision!=body.get('revision'):raise ValidationError('记录版本已变化')
    with mutation(ctx.actor,ctx.project,source=source,action=action_id):
        from pipecloud.services.business_tables import save_row
        row=save_row(ctx.project,table_id,{'values':{**row.values,**transition.get('set',{})},'revision':body.get('revision'),'schemaRevision':body.get('schemaRevision')},row_id)
        meta.state=transition['to'];meta.save(update_fields=['state'])
        row.platform_metadata=meta
        RecordRevision.objects.filter(pk=row._platform_revision_id).update(current=record_lifecycle.snapshot(row))
    return {'row':receipt(ctx,row)}
