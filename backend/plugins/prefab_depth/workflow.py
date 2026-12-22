from plugins.pcf_idf.api import require_access, authorize_inputs, execute_files
from .options import validate


def authorize(ctx, payload):
    require_access(ctx, 'prefab_depth', write=True)
    from .sources import source_context
    source = source_context(ctx, payload.get('source_project_id', ctx.project.pk)) if isinstance(payload, dict) else ctx
    inputs = {key: value for key, value in payload.items() if key != 'source_project_id'} if isinstance(payload, dict) else payload
    authorize_inputs(ctx, inputs, external=True, source_context=source, allow_table_files=True)
    validate(payload['options'])


def execute(job, payload):
    authorize(job.context, payload)
    from .sources import source_context
    source = source_context(job.context, payload.get('source_project_id', job.context.project.pk))
    return execute_files(job, payload, module='plugins.prefab_depth.runner', source_context=source)
