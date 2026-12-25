"""Authorized reuse of design files owned by another application."""
from django.core.exceptions import ValidationError
from django.db import transaction

from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files, jobs
from platform_core.applications import visible_applications
from platform_core.context import Context
from platform_core.job_views import payload as job_payload
from .workflow import require_access


def source_context(ctx, source_id):
    if type(source_id) is not int or not 0 < source_id < 2**63:
        raise ValidationError('来源应用编号无效')
    project = visible_applications(Project.objects.all()).get(pk=source_id)
    require_permission(ctx.user, project, 'project.view')
    return Context(ctx.user, project)


def listing(ctx, source_id, params, *, plugin_id='pcf_idf'):
    require_access(ctx, plugin_id)
    source = source_context(ctx, source_id)
    if 'folder_id' in params:
        from platform_core.file_sources import listing as folder_listing
        result = folder_listing(source, params)
    else:
        result = files.readable_listing(source, extensions=('pcf', 'idf'), search=params.get('search', ''), page=params.get('page', 1))
    return {**result,
            'source_project': {'id': source.project.pk, 'name': source.project.project_name}}


@transaction.atomic
def submit(ctx, source_id, selected, options, selection=None):
    from .workflow import authorize
    require_access(ctx,write=True)
    if selection is not None:
        from platform_core.file_selection import manifest
        selected=manifest(source_context(ctx,source_id),selected,selection)
        if not selected:return {'job':None,'skipped':True}
    payload = {'source_project_id': source_id, 'files': selected, 'options': options}
    authorize(ctx, payload)
    return {'job': job_payload(jobs.enqueue(ctx, 'pcf_idf.parse', payload))}


def selection_preview(ctx,source_id,body,*,plugin_id='pcf_idf'):
    require_access(ctx,plugin_id)
    from platform_core.file_selection import preview
    return preview(source_context(ctx,source_id),body.get('files',[]),body.get('selection',{}),search=body.get('search',''),page=body.get('page',1))
