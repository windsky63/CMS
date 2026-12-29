"""Reuse only a locked schema inside a short write transaction; never cache user grants."""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from functools import wraps
from django.db import transaction
from django.core.exceptions import ValidationError
from pipecloud.models import Project

_table=ContextVar('prepared_import_table',default=None)


@contextmanager
def prepared_writes(project, table_ids):
    """Lock owners in a stable order; reuse only local schemas, never sharing grants."""
    from .form_access import resolve
    from pipecloud.models import BusinessTable
    ids = set(table_ids)
    if any(type(identity) is not int or identity <= 0 for identity in ids):
        raise ValidationError('表单标识无效')
    with transaction.atomic():
        initial = [resolve(project, identity, write=True) for identity in sorted(ids)]
        owners = {project.pk, *(table.project_id for table in initial)}
        list(Project.objects.select_for_update().filter(pk__in=owners).order_by('pk'))
        for table in initial:
            if resolve(project, table.pk, write=True).project_id != table.project_id:
                raise ValidationError('表单归属已变化，请重试')
        local_ids = [table.pk for table in initial if table.project_id == project.pk]
        local = {table.pk: table for table in BusinessTable.objects.filter(project=project, pk__in=local_ids)
                 .select_related('presentation', 'formbehavior', 'project')}
        token = _table.set((project.pk, local))
        try:
            with ExitStack() as stack:
                from .record_rules import installed, import_string, supports_batch_creation
                if supports_batch_creation():
                    for plugin in installed():
                        for path in plugin.record_hooks:
                            prepare = getattr(import_string(path), 'prepare_tables', None)
                            if prepare is not None:
                                stack.enter_context(prepare(project, local))
                yield local
        finally:
            _table.reset(token)


def prepared_table(project,table_id):
    value=_table.get()
    if not value or value[0]!=project.pk:return None
    return value[1].get(table_id) if isinstance(value[1],dict) else value[1] if value[1].pk==table_id else None


@contextmanager
def prepared_tables(project,table_ids):
    """Reuse owned schemas only while the application write lock remains held."""
    from pipecloud.models import BusinessTable
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=project.pk)
        ids=set(table_ids)
        tables={table.pk:table for table in BusinessTable.objects.filter(project=project,pk__in=ids).select_related('presentation','formbehavior')}
        if set(tables)!=ids:raise ValidationError('导入表单不存在或不属于当前应用')
        token=_table.set((project.pk,tables))
        try:yield tables
        finally:_table.reset(token)


def prepared_import(fn):
    @wraps(fn)
    def wrapped(ctx,plan,*args,**kwargs):
        from .form_access import resolve
        with transaction.atomic():
            with prepared_writes(ctx.project, [plan['table_id']]):
                return fn(ctx,plan,*args,**kwargs)
    return wrapped
