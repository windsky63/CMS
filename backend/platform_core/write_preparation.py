"""Reuse only a locked schema inside a short write transaction; never cache user grants."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from django.db import transaction
from pipecloud.models import Project

_table=ContextVar('prepared_import_table',default=None)


def prepared_table(project,table_id):
    value=_table.get()
    return value[1] if value and value[0]==project.pk and value[1].pk==table_id else None


def prepared_import(fn):
    @wraps(fn)
    def wrapped(ctx,plan,*args,**kwargs):
        from .form_access import resolve
        with transaction.atomic():
            table=resolve(ctx.project,plan['table_id'],write=True)
            Project.objects.select_for_update().get(pk=table.project_id)
            table=resolve(ctx.project,table.pk,write=True)
            token=_table.set((ctx.project.pk,table))
            try:return fn(ctx,plan,*args,**kwargs)
            finally:_table.reset(token)
    return wrapped
