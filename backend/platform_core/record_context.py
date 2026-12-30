"""Server-controlled context; request bodies never select actors or bypass flags."""
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field


@dataclass(frozen=True)
class MutationContext:
    actor: object = None
    project: object = None
    source: str = 'system'
    action: str = ''
    workflow_rows: frozenset = field(default_factory=frozenset)


_current = ContextVar('erp_record_context', default=MutationContext())


def current(): return _current.get()


@contextmanager
def mutation(actor, project=None, source='service', action='', workflow_rows=()):
    token = _current.set(MutationContext(actor, project, source, action, frozenset(workflow_rows)))
    try: yield
    finally: _current.reset(token)


class RequestContextMiddleware:
    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        from .role_access import permission_read
        read = request.method in ('GET', 'HEAD') or (request.method == 'POST' and request.path.endswith('/query/'))
        with (permission_read() if read else nullcontext()), mutation(getattr(request, 'user', None), source='http'):
            return self.get_response(request)
