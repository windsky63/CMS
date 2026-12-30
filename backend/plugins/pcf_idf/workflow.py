"""Shared, application-scoped file jobs; no business-plugin implementation imports."""
from platform_core.role_access import permission_read
import json
import os
import re
import subprocess
import sys
import time
import shutil
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files import File
from django.db import transaction

from pipecloud.services.rbac import require_permission
from platform_core import files, jobs
from platform_core.job_views import payload as job_payload
from platform_core.registry import installed
from .process_guard import filesystem_path

@contextmanager
def task_directory():
    with TemporaryDirectory(prefix='erp-design-') as temporary:
        try:
            yield Path(temporary)
        finally:
            shutil.rmtree(filesystem_path(temporary), ignore_errors=True)


@permission_read()
def require_access(ctx, plugin_id='pcf_idf', *, write=False):
    if plugin_id not in {item.id for item in installed()}:
        raise PermissionDenied('功能插件已停用')
    if plugin_id != 'pcf_idf':
        from platform_core.applications import require_application
        require_application(ctx.project, ctx.user, plugin_id)
    for code in ('project.view', plugin_id + '.view'):
        require_permission(ctx.user, ctx.project, code)
    if write:
        for code in ('project.edit', plugin_id + '.run'):
            require_permission(ctx.user, ctx.project, code)


def safe_segment(value, *, max_length=120):
    if (not isinstance(value, str) or not 1 <= len(value) <= max_length or value in ('.', '..')
            or value != value.strip() or value.endswith('.') or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', value)
            or value.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}):
        raise ValidationError('文件名或单元名称无效，请移除路径及特殊字符')
    return value


def authorize_inputs(ctx, payload, *, external=False, source_context=None, allow_table_files=False):
    if not isinstance(payload, dict) or set(payload) != {'files', 'options', *({'external'} if external else set())}:
        raise ValidationError('任务参数无效')
    if not isinstance(payload['options'], dict) or not isinstance(payload['files'], list) or not payload['files']:
        raise ValidationError('请选择至少一个设计文件')
    seen, names = set(), set()
    entries = [*payload['files'], *([payload['external']] if external and payload['external'] else [])]
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {'id', 'revision', 'unit'} or type(entry['id']) is not int
                or type(entry['revision']) is not int or entry['id'] in seen):
            raise ValidationError('输入文件标识或版本无效')
        seen.add(entry['id'])
    groups = {}
    for index, entry in enumerate(entries):
        owner_context = (source_context or ctx) if index < len(payload['files']) else ctx
        group = groups.setdefault(owner_context.project.pk, {'context': owner_context, 'ids': []})
        group['ids'].append(entry['id'])
    stored_files = {}
    for group in groups.values():
        stored_files.update(files.get_many(group['context'], group['ids']))
    for index, entry in enumerate(entries):
        is_source = index < len(payload['files'])
        owner_context = (source_context or ctx) if is_source else ctx
        stored = stored_files[entry['id']]
        safe_segment(stored.name, max_length=240)
        safe_segment(entry['unit'])
        allowed = {'.xlsx'} if index == len(payload['files']) else {'.idf', '.pcf'}
        if (stored.project_id != owner_context.project.pk or (stored.table_id is not None and not (is_source and allow_table_files)) or stored.revision != entry['revision']
                or Path(stored.name).suffix.lower() not in allowed):
            raise ValidationError('输入文件不属于当前应用、类型不符或版本已变化')
        identity = (entry['unit'].casefold(), stored.name.casefold())
        if identity in names:
            raise ValidationError('同一单元中不能上传同名文件，请调整单元或文件名')
        names.add(identity)
        if not any(version.number == entry['revision'] for version in stored.versions.all()):
            raise stored.versions.model.DoesNotExist()


@transaction.atomic
def upload(ctx, uploaded, units, options, *, kind='pcf_idf.parse', external=None):
    plugin_id = kind.split('.')[0]
    require_access(ctx, plugin_id, write=True)
    if not isinstance(uploaded, list) or not uploaded:
        raise ValidationError('请选择至少一个设计文件')
    if units is None:
        units = ['未指定单元'] * len(uploaded)
    if not isinstance(units, list) or len(units) != len(uploaded):
        raise ValidationError('请为每个设计文件指定单元')
    for content in [*uploaded, *([external] if external else [])]:
        files.validate_upload(content)
    names = set()
    for content, unit in zip(uploaded, units):
        safe_segment(content.name, max_length=240)
        safe_segment(unit)
        identity = (unit.casefold(), content.name.casefold())
        if Path(content.name).suffix.lower() not in {'.pcf', '.idf'} or identity in names:
            raise ValidationError('请使用 PCF/IDF 文件，同一单元中的文件名不能重复')
        names.add(identity)
    if external and Path(external.name).suffix.lower() != '.xlsx':
        raise ValidationError('外部焊口表须为 XLSX 文件')
    # Validate options before writing any file to private storage.
    if plugin_id == 'pcf_idf' and options != {}:
        raise ValidationError('不支持的解析参数')
    payload = {'files': [], 'options': options}
    for content, unit in zip(uploaded, units):
        item = files.upload(ctx, content)
        payload['files'].append({'id': item['id'], 'revision': item['revision'], 'unit': unit})
    if plugin_id != 'pcf_idf':
        item = files.upload(ctx, external) if external else None
        payload['external'] = {'id': item['id'], 'revision': item['revision'], 'unit': '外部资料'} if item else None
    return {'job': job_payload(jobs.enqueue(ctx, kind, payload))}


def authorize(ctx, payload):
    require_access(ctx, write=True)
    from .sources import source_context
    has_source = isinstance(payload, dict) and 'source_project_id' in payload
    source = source_context(ctx, payload['source_project_id']) if has_source else ctx
    inputs = {key: value for key, value in payload.items() if key != 'source_project_id'} if isinstance(payload, dict) else payload
    authorize_inputs(ctx, inputs, source_context=source, allow_table_files=has_source)
    if payload['options'] != {}:
        raise ValidationError('不支持的解析参数')


def materialize(ctx, entry, root):
    version, stream = files.download(ctx, entry['id'], entry['revision'])
    try:
        destination = filesystem_path(root / safe_segment(entry['unit']) / safe_segment(version.file.name, max_length=240))
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open('wb') as output:
            while chunk := stream.read(1024 * 1024):
                output.write(chunk)
    finally:
        stream.close()
    return destination


def run_isolated(job, module, root, configuration):
    configuration = {**configuration, 'parent_pid': os.getpid()}
    config_path = root / 'task.json'
    config_path.write_text(json.dumps(configuration, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    with (root / 'process.log').open('wb') as log:
        process = subprocess.Popen([sys.executable, '-m', module, str(config_path)],
                                   cwd=Path(__file__).resolve().parents[2], stdout=log, stderr=log,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            while process.poll() is None:
                job.checkpoint(35, '正在处理设计文件与计算结果')
                time.sleep(.5)
            if process.returncode:
                error_path = root / 'error.json'
                detail = json.loads(error_path.read_text(encoding='utf-8'))['error'] if error_path.exists() else '计算进程失败，请检查设计文件或服务日志'
                raise ValidationError(str(detail)[:1500])
            job.checkpoint(80, '正在保存结果与核查资料')
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def execute_files(job, payload, *, module, source_context=None):
    with task_directory() as root:
        source_context = source_context or job.context
        paths = [materialize(source_context, entry, root/'inputs') for entry in payload['files']]
        external = materialize(job.context, payload['external'], root/'external') if payload.get('external') else None
        output = root/'output'
        configuration = {'input': str(filesystem_path(root/'inputs')), 'paths': [str(path) for path in paths],
                         'units': [entry['unit'] for entry in payload['files']],
                         'external': str(external) if external else None, 'output': str(output),
                         'project_name': job.context.project.project_name, 'options': payload['options']}
        run_isolated(job, module, root, configuration)
        published = []
        # File rows and completed job become visible together. Any rolled-back
        # physical objects are reclaimed by the platform's orphan cleanup.
        with job.atomic():
            for name in ('result.json', 'result.xlsx', 'result-运行后.xlsx', 'result-外部补充.xlsx', 'report.json', 'audit.zip'):
                path = output/name
                if not path.is_file():
                    continue
                with path.open('rb') as content:
                    stored = files.upload(job.context, File(content, name=f'{job.job_id}-{name}'))
                published.append({'id': stored['id'], 'name': name, 'revision': stored['revision']})
            if not any(item['name'] == 'result.json' for item in published):
                raise ValidationError('计算结果不完整')
            summary = json.loads((output/'summary.json').read_text(encoding='utf-8'))
            summary.update(source_project_id=source_context.project.pk, source_project_name=source_context.project.project_name)
            job.complete({'schema': 1, 'files': published, 'summary': summary})
    return {}


def execute(job, payload):
    authorize(job.context, payload)
    from .sources import source_context
    source = source_context(job.context, payload['source_project_id']) if 'source_project_id' in payload else job.context
    return execute_files(job, payload, module='plugins.pcf_idf.runner', source_context=source)


def read_result(ctx, job_id, *, kind='pcf_idf.parse'):
    require_access(ctx, kind.split('.')[0])
    item = jobs.owned(ctx, job_id)
    if item.kind != kind or item.status != 'succeeded':
        raise ValidationError('任务尚未完成或类型不符')
    reference = next(row for row in item.result['files'] if row['name'] == 'result.json')
    try:
        version, stream = files.download(ctx, reference['id'], reference['revision'])
    except FileNotFoundError as exc:
        raise ValidationError('结果文件缺失，请恢复文件备份或重新上传设计文件并重新解析。') from exc
    try:
        if version.file.project_id != ctx.project.pk:
            raise PermissionDenied('结果不属于当前应用')
        data = json.load(stream)
    finally:
        stream.close()
    return item, reference, data


def result(ctx, job_id, params, *, kind='pcf_idf.parse'):
    item, reference, data = read_result(ctx, job_id, kind=kind)
    sheets = data['sheets']
    sheet = params.get('sheet') or next(iter(sheets))
    if sheet not in sheets:
        raise ValidationError('结果工作表不存在')
    offset = max(0, int(params.get('offset', 0)))
    limit = min(200, max(1, int(params.get('limit', 100))))
    rows = sheets[sheet]
    model = data.get('model')
    model_preview = {'model': {
        **{key: model[key] for key in ('pipelineName', 'projectName', 'pipelines', 'units', 'sourceType') if key in model},
        'components': model['components'][offset:offset + limit], 'total': len(model['components']),
        'offset': offset, 'limit': limit,
    }} if model else {}
    return {'sheet': sheet, 'sheets': list(sheets), 'columns': list(dict.fromkeys(key for row in rows for key in row)),
            'rows': rows[offset:offset + limit], 'total': len(rows), 'offset': offset, 'limit': limit,
            'summary': item.result['summary'], 'files': item.result['files'], **model_preview}
