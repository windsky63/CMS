"""Read existing design files through their owner's permissions, without copying."""
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction

from platform_core import files, jobs
from platform_core.job_views import payload as job_payload
from plugins.pcf_idf.api import require_access
from .options import validate


def source_context(ctx, source_id):
    from plugins.pcf_idf.api import source_context as service
    return service(ctx, source_id)


def listing(ctx, source_id, params):
    from plugins.pcf_idf.api import source_files
    return source_files(ctx, source_id, params, plugin_id='prefab_depth')


@transaction.atomic
def submit(ctx, source_id, selected, options, external=None, selection=None):
    require_access(ctx, 'prefab_depth', write=True)
    source_context(ctx, source_id)
    options = validate(options)
    if selection is not None:
        from platform_core.file_selection import manifest
        selected=manifest(source_context(ctx,source_id),selected,selection)
        if not selected:return {'job':None,'skipped':True}
    payload = {'source_project_id': source_id, 'files': selected, 'options': options, 'external': None}
    # Check file references and versions before writing any optional upload.
    from .workflow import authorize
    authorize(ctx, payload)
    if external:
        if Path(external.name).suffix.lower() != '.xlsx':
            raise ValidationError('外部焊口表须为 XLSX 文件')
        stored = files.upload(ctx, external)
        payload['external'] = {'id': stored['id'], 'revision': stored['revision'], 'unit': '外部资料'}
    return {'job': job_payload(jobs.enqueue(ctx, 'prefab_depth.calculate', payload))}
