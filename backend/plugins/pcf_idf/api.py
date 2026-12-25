"""Public PCF/IDF contract v1; shared by construction and prefab calculation."""
from .parsing import parse_files, parser_session
from .parsers import pcf, idf
from .parsers.connections import reference_identity


def parser_sources():
    """Read-only source inventory for reproducible algorithm snapshots."""
    from pathlib import Path
    sources = {f'source_parsers/{path.name}': path for path in Path(__file__).with_name('parsers').iterdir()
               if path.is_file() and path.suffix in ('.py', '.json')}
    sources.update({f'parser_service/{name}': Path(__file__).with_name(name)
                    for name in ('api.py', 'parsing.py', 'runner.py', 'process_guard.py', 'SOURCE.json')})
    return sources


def require_access(ctx, plugin_id='pcf_idf', *, write=False):
    from .workflow import require_access as service
    return service(ctx, plugin_id, write=write)


def authorize_inputs(ctx, payload, *, external=False, source_context=None, allow_table_files=False):
    from .workflow import authorize_inputs as service
    return service(ctx, payload, external=external, source_context=source_context, allow_table_files=allow_table_files)


def upload_inputs(ctx, uploaded, units, options, *, kind, external=None):
    from .workflow import upload
    return upload(ctx, uploaded, units, options, kind=kind, external=external)


def execute_files(job, payload, *, module, source_context=None):
    from .workflow import execute_files as service
    return service(job, payload, module=module, source_context=source_context)


def result_preview(ctx, job_id, params, *, kind):
    from .workflow import result
    return result(ctx, job_id, params, kind=kind)


def parsed_result(ctx, job_id):
    """Read an owned, completed parse and its immutable result-file reference."""
    from .workflow import read_result
    return read_result(ctx, job_id)


def endpoint(methods):
    from .views import endpoint as decorator
    return decorator(methods)


def runner_main(execute_fn):
    from .runner import main
    return main(execute_fn)

__all__ = ['parse_files', 'parser_session', 'pcf', 'idf', 'reference_identity', 'parser_sources']


def source_context(ctx, source_id):
    from .sources import source_context as service
    return service(ctx, source_id)


def source_files(ctx, source_id, params, *, plugin_id='pcf_idf'):
    from .sources import listing
    return listing(ctx, source_id, params, plugin_id=plugin_id)


def source_selection(ctx,source_id,body,*,plugin_id='pcf_idf'):
    from .sources import selection_preview
    return selection_preview(ctx,source_id,body,plugin_id=plugin_id)
