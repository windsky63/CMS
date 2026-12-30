"""Deferred cleanup of a confirmed trash snapshot. Never commit a partial purge."""
from platform_core.role_access import permission_read
from django.core.exceptions import ValidationError
from django.core import signing
from . import jobs, record_lifecycle
from .context import Context
from .form_access import resolve
from .role_access import require

LIMIT = 500


def large(table):
    from pipecloud.models import BusinessTableRow
    return BusinessTableRow.all_objects.filter(table=table, platform_metadata__deleted_at__isnull=False)[LIMIT:LIMIT+1].exists()


def enqueue(project, actor, table, version):
    proof = signing.dumps([project.pk,actor.pk,table.pk,table.revision,version], salt='form.trash')
    return jobs.enqueue(Context(actor,project),'platform.empty_trash',{'confirmation':proof})


@permission_read()
def authorize(ctx,payload):
    try:
        project, actor, table_id, revision, version = signing.loads(payload['confirmation'], salt='form.trash')
    except (KeyError,ValueError,TypeError,AttributeError,signing.BadSignature):
        raise ValidationError('请从表单设计确认清空回收站')
    table = resolve(ctx.project,table_id,write=True)
    if project != ctx.project.pk or actor != ctx.user.pk or table.project_id != project:
        raise ValidationError('回收站任务与当前应用或操作人不匹配')
    for code in ('form.design','form.record.delete'):
        require(ctx.user,ctx.project,code,table)
    return table, revision, version


def execute(job,payload):
    job.checkpoint(5,'正在核对回收站记录')
    with job.atomic():
        ctx = job.context
        table, revision, version = authorize(ctx,payload)
        if table.revision != revision or table.schema_busy:
            raise ValidationError('表单设计已变化，请重新确认清空回收站')
        record_lifecycle.empty_and_disable(ctx.project,ctx.user,table,version)
        job.complete({'table_id':table.pk})
    return {}
