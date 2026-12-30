"""Whitelisted CMS form exports through the common task and file services."""
from io import BytesIO
import json
from tempfile import SpooledTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files import File
from django.db import connection, transaction
from django.http import FileResponse
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from platform_core import files, jobs
from platform_core.data import DataContext, query
from platform_core.data_access import authorize as authorize_table
from platform_core.role_access import permission_read
from .services import Repository, config, role_spec


def selected(ctx, payload):
    if not isinstance(payload, dict) or set(payload) != {'fileIds'} or not isinstance(payload['fileIds'], list) or not 1 <= len(payload['fileIds']) <= 100:
        raise ValidationError('请选择 1 至 100 个业务文件')
    bindings = config(ctx.project, ctx.user)['values']['bindings']
    roles = []
    for identity in payload['fileIds']:
        if not isinstance(identity, str) or not identity.startswith('role:') or identity[5:] not in bindings:
            raise ValidationError('导出文件不属于当前应用业务文件树')
        role = identity[5:]
        if role not in roles:
            roles.append(role)
    return roles


@permission_read()
def authorize(ctx, payload):
    for role in selected(ctx, payload):
        repo = Repository(ctx.project, ctx.user, role)
        # Authorization must not fetch rows or build full table descriptions.
        # Execution still reads through the permission-aware public query API.
        authorize_table(ctx.project, ctx.user, repo.table)


@permission_read()
def tree(ctx):
    nodes = []
    for role in config(ctx.project, ctx.user)['values']['bindings']:
        try:
            authorize(ctx, {'fileIds': ['role:' + role]})
        except PermissionDenied:
            continue
        nodes.append({'id': 'role:' + role, 'type': 'file', 'name': role_spec(role)['name'] + '.xlsx', 'sheets': ['数据']})
    return {'projectName': ctx.project.project_name, 'tree': [{'id': 'pipecloud', 'type': 'directory', 'name': 'PipeCloud', 'children': nodes}]}


def execute(job, payload):
    authorize(job.context, payload)
    roles = selected(job.context, payload)
    total = 0
    with SpooledTemporaryFile(max_size=8 * 1024 * 1024) as raw:
        with ZipFile(raw, 'w', compression=ZIP_DEFLATED) as archive:
            for index, role in enumerate(roles):
                job.checkpoint(5 + int(index / len(roles) * 80), f'导出 {role_spec(role)["name"]}')
                repo = Repository(job.context.project, job.context.user, role)
                keys = list(repo.binding['fields'])
                actual = [repo.binding['fields'][key] for key in keys]
                labels = {field['key']: field['label'] for field in role_spec(role)['fields']}
                book = Workbook(write_only=True); sheet = book.create_sheet('数据')
                def append(values):
                    cells = []
                    for value in values:
                        text = '' if value is None else json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else str(value)
                        if len(text) > 32767:
                            raise ValidationError('字段超过 Excel 单元格长度限制，请通过文件中心读取完整解析结果')
                        cell = WriteOnlyCell(sheet, value=text); cell.data_type = 's'; cells.append(cell)
                    sheet.append(cells)
                append([labels[key] for key in keys])
                try:
                    with connection.cursor() as cursor:
                        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                    with transaction.atomic():
                        page = 1
                        while True:
                            result = query(DataContext(job.context.user, job.context.project, 'pipecloud.export'), repo.table.pk,
                                           {'page': page, 'page_size': 500, 'fields': actual})
                            for row in result['rows']:
                                append([row['values'].get(key) for key in actual])
                                total += 1
                            job.check()
                            if page >= result['totalPages']:
                                break
                            page += 1
                    buffer = BytesIO(); book.save(buffer)
                    archive.writestr(role + '.xlsx', buffer.getvalue())
                finally:
                    book.close()
                if raw.tell() > settings.ERP_MAX_FILE_SIZE:
                    raise ValidationError('导出文件超过文件中心大小限制，请分批导出')
        raw.seek(0)
        with job.atomic():
            authorize(job.context, payload)
            table = Repository(job.context.project, job.context.user, roles[0]).table
            stored = files.generate(job.context, File(raw, name=f'pipecloud-export-{job.job_id}.zip'), table.pk)
            job.complete({'file_id': stored['id'], 'file_version': stored['version'], 'rows': total})
    return {}


def status(ctx, job):
    return {'jobId': job.pk, 'status': 'completed' if job.status == 'succeeded' else 'failed' if job.status == 'cancelled' else job.status,
            'progress': job.progress, 'message': job.message, 'error': jobs.public_error(job.error, job.pk)}


def owned(ctx, job_id, *, check_sources=True):
    job = jobs.owned(ctx, job_id)
    if job.kind != 'pipecloud.export':
        raise ValidationError('不是当前业务文件的导出任务')
    if check_sources:
        authorize(ctx, job.payload)
    return job


def download(ctx, job_id):
    job = owned(ctx, job_id)
    if job.status != 'succeeded':
        raise ValidationError('导出尚未完成')
    _, content = files.download(ctx, job.result['file_id'], job.result['file_version'])
    return FileResponse(content, as_attachment=True, filename=f'pipecloud-{ctx.project.pk}.zip')
