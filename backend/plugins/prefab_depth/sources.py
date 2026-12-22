"""Read existing design files through their owner's permissions, without copying."""
from pathlib import Path

from django.core.exceptions import ValidationError
from django.db import transaction

from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files, jobs
from platform_core.applications import visible_applications
from platform_core.context import Context
from platform_core.job_views import payload as job_payload
from plugins.pcf_idf.api import require_access
from .options import validate


def source_context(ctx, source_id):
    if type(source_id) is not int or not 0 < source_id < 2**63:
        raise ValidationError('来源应用编号无效')
    project = visible_applications(Project.objects.all()).get(pk=source_id)
    require_permission(ctx.user, project, 'project.view')
    return Context(ctx.user, project)


def listing(ctx, source_id, params):
    require_access(ctx, 'prefab_depth')
    source = source_context(ctx, source_id)
    return {**files.readable_listing(source, extensions=('pcf', 'idf'), search=params.get('search', ''), page=params.get('page', 1)),
            'source_project': {'id': source.project.pk, 'name': source.project.project_name}}


@transaction.atomic
def submit(ctx, source_id, selected, options, external=None):
    require_access(ctx, 'prefab_depth', write=True)
    source_context(ctx, source_id)
    options = validate(options)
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
