"""Reuse binding configuration only within an owned, locked write preparation."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from django.db import transaction
from pipecloud.models import Project
from platform_core.write_preparation import prepared_table
from .models import FormBinding


_bindings = ContextVar('pipecloud_prepared_bindings', default=None)


@contextmanager
def prepared_bindings(project, *, require_all=True):
    from .services import retired_specs
    bindings = list(FormBinding.objects.filter(workspace__project=project).select_related('workspace__project'))
    state = {'project': project.pk, 'revision': bindings[0].workspace.revision if bindings else 0,
             'tables': {}, 'roles': {item.role: item for item in bindings}, 'checked': set()}
    for binding in bindings:
        state['tables'].setdefault(binding.table_id, []).append(binding)
    if require_all and any(prepared_table(project, item.table_id) is None for item in bindings
           if item.role not in retired_specs()):
        raise ValueError('Binding preparation requires locked owned table schemas')
    token = _bindings.set(state)
    try:
        yield
    finally:
        _bindings.reset(token)


def state(project):
    value = _bindings.get()
    return value if value and value['project'] == project.pk else None


def for_table(table):
    value = state(table.project)
    if value is not None and prepared_table(table.project, table.pk) is table:
        return value['tables'].get(table.pk, [])
    return FormBinding.objects.filter(table=table, workspace__project_id=table.project_id).select_related('workspace__project')


def for_role(project, role):
    value = state(project)
    if value is not None:
        return value['roles'].get(role)
    return FormBinding.objects.filter(workspace__project=project, role=role).first()


@contextmanager
def prepare_hook_tables(project, tables):
    if state(project) is not None:
        yield
    else:
        with prepared_bindings(project, require_all=False):
            yield


@contextmanager
def prepared_business_writes(ctx):
    if state(ctx.project) is not None:
        yield
        return
    from platform_core.write_preparation import prepared_tables
    from .services import templates
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        ids = FormBinding.objects.filter(workspace__project=ctx.project, role__in=templates()).values_list('table_id', flat=True)
        with prepared_tables(ctx.project, ids), prepared_bindings(ctx.project):
            yield


def prepared_operation(fn):
    @wraps(fn)
    def wrapped(ctx, *args, **kwargs):
        with prepared_business_writes(ctx):
            return fn(ctx, *args, **kwargs)
    return wrapped
