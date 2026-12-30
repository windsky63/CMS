"""Explicit application grants; only the owner can manage form structure."""
from platform_core.role_access import permission_read
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from pipecloud.models import BusinessTable, Project
from pipecloud.services.rbac import require_permission
from .models import FormShare


def private_form_query():
    """Retained plugin business data stays private even while its UI is disabled."""
    from .registry import discover
    from django.utils.module_loading import import_string
    private = Q(pk__in=[])
    for plugin in discover().values():
        if plugin.private_forms:
            private |= Q(pk__in=import_string(plugin.private_forms)())
    return private


def accessible(project, actor=None, *, write=False):
    from .applications import visible_applications
    owners = visible_applications(Project.objects.all())
    tables = BusinessTable.objects.filter(
        Q(project=project) | Q(shared_access__project=project, shared_access__project__in=owners,
                               shared_access__mode__in=['write'] if write else ['read', 'write']),
        project__in=owners,
    ).exclude(~Q(project=project) & private_form_query()).select_related('presentation').distinct()
    if actor is not None:
        from .role_access import visible_ids
        tables = tables.filter(pk__in=visible_ids(actor, project, tables))
    return tables


def catalogs_by_project(projects):
    """Owned and readable shared form names for an already authorized application list."""
    from .applications import visible_applications
    project_ids = {project.pk for project in projects}
    result = {pk: {} for pk in project_ids}
    if not project_ids:return {}
    owners = visible_applications(Project.objects.all())
    owned = BusinessTable.objects.filter(project_id__in=project_ids, project__in=owners)
    for table in owned.values('id', 'name', 'project_id'):
        result[table['project_id']][table['id']] = {'id':table['id'], 'name':table['name']}
    shared = BusinessTable.objects.filter(project__in=owners, shared_access__project_id__in=project_ids, shared_access__project__in=owners,
                                         shared_access__mode__in=['read', 'write']).exclude(private_form_query())
    for table in shared.values('id', 'name', 'shared_access__project_id'):
        result[table['shared_access__project_id']][table['id']] = {'id':table['id'], 'name':table['name']}
    return {pk: [tables[identity] for identity in sorted(tables)] for pk, tables in result.items()}


def resolve(project, table_id, write=False):
    from .write_preparation import prepared_table
    prepared=prepared_table(project,table_id)
    if prepared is not None:return prepared
    from .applications import visible_applications
    # Record validation and import call this repeatedly. Owned forms need no sharing joins
    # or plugin-specific private-form queries, but the owner's application must be active.
    own = BusinessTable.objects.filter(
        pk=table_id, project=project, project__in=visible_applications(Project.objects.all()),
    ).select_related('presentation').first()
    if own:
        return own
    table = accessible(project).filter(pk=table_id).first()
    if not table:
        raise BusinessTable.DoesNotExist('表单不存在或未向当前应用共享')
    if write and table.project_id != project.pk and not FormShare.objects.filter(table=table, project=project, mode='write').exists():
        raise PermissionDenied('此表单仅向当前应用开放只读访问')
    return table


def resolve_private(project, table_id):
    """Resolve a form eligible for exclusive ownership, including before the first binding."""
    table = resolve(project, table_id)
    if table.project_id != project.pk:
        raise ValidationError('业务表单必须归属当前项目')
    if FormShare.objects.filter(table=table, mode__in=['read', 'write']).exists():
        raise ValidationError('该表单仍有跨应用共享授权，请先撤销共享')
    return table


def describe_access(table, project):
    own = table.project_id == project.pk
    grant = None if own else FormShare.objects.filter(table=table, project=project).first()
    return {'owner_project_id': table.project_id, 'shared': not own,
            'access': 'owner' if own else grant.mode if grant else 'none'}


@transaction.atomic
def set_share(owner, actor, table_id, body):
    with permission_read():
        require_permission(actor, owner, 'form.design')
        require_permission(actor, owner, 'project.edit')
    Project.objects.select_for_update().get(pk=owner.pk)
    table = BusinessTable.objects.get(project=owner, pk=table_id)
    from .role_access import require
    require(actor, owner, 'form.design', table)
    target = Project.objects.get(pk=body.get('project_id'))
    if target.pk == owner.pk:
        raise ValidationError('无需共享给所属应用自身')
    require_permission(actor, target, 'project.edit')
    mode = body.get('mode')
    if mode not in ('read', 'write', 'none'):
        raise ValidationError('共享模式无效')
    if mode != 'none' and BusinessTable.objects.filter(pk=table.pk).filter(private_form_query()).exists():
        raise ValidationError('该业务表单按项目隔离，不能共享给其他项目；基础资料请使用普通 CMS 表单或字典')
    grant = FormShare.objects.filter(table=table, project=target).first()
    if body.get('revision') != (grant.revision if grant else 0):
        raise ValidationError('共享授权已变化，请刷新后重试')
    if grant:
        grant.mode = mode; grant.revision += 1; grant.actor = actor; grant.save()
    else:
        FormShare.objects.create(table=table, project=target, mode=mode, actor=actor)
