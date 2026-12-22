"""One successful initialization import per CMS application, with a private file preview."""
from datetime import date, datetime
from pathlib import PurePath
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from platform_core.imports import open_workbook
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files
from .models import Workspace, InitializationArtifact
from .services import Repository, role_spec

LIMIT = 50000


def assert_importable(ctx):
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    workspace = Workspace.objects.get(project=ctx.project)
    repo = Repository(ctx.project, ctx.user, 'InitializationWeldRow')
    if workspace.initialization_imported_at or repo.table.rows.exists():
        raise ValidationError('当前项目已导入初始化数据，不能再次导入，请创建新的项目应用')
    return workspace


def read_workbook(content):
    from .algorithms.initialization.init_config import COLUMN_ALIASES
    fields = [f for f in role_spec('InitializationWeldRow')['fields'] if f['key'] not in {'record_key', 'source_file', 'common_data', 'sheet_name', 'row_index'}]
    labels = {f['label']: f['key'] for f in fields}
    aliases = {alias: labels[canonical] for canonical, values in COLUMN_ALIASES.items() if canonical in labels for alias in values}
    aliases.update(labels)
    aliases.update({'焊口区域': 'weld_area', '材质代码': 'material_type', '材料类型': 'material_type', '连接类型': 'joint_type'})
    workbook = open_workbook(content, max_bytes=256 * 1024 * 1024, data_only=True)
    sheets = {}; seen = set(); count = 0
    try:
        for sheet in workbook:
            if sheet.max_column and sheet.max_column > 1000 or sheet.max_row and sheet.max_row > LIMIT + 1:
                raise ValidationError('工作表超过行数或列数限制，请清除多余格式或拆分项目数据')
            iterator = sheet.iter_rows(values_only=True)
            header = next(iterator, None)
            if not header:
                continue
            header = [str(item).strip() if item is not None else '' for item in header]
            named = [item for item in header if item]
            if len(named) != len(set(named)):
                raise ValidationError(f'工作表 {sheet.title} 存在重复列名')
            keys = [aliases.get(item) for item in header]
            mapped = [key for key in keys if key]
            if 'library_seq' not in mapped:
                raise ValidationError(f'工作表 {sheet.title} 缺少库序号字段')
            if len(mapped) != len(set(mapped)):
                raise ValidationError(f'工作表 {sheet.title} 存在重复业务字段')
            rows = []
            for index, values in enumerate(iterator, 2):
                if all(value is None or str(value).strip() == '' for value in values):
                    continue
                count += 1
                if count > LIMIT:
                    raise ValidationError(f'初始化文件超过 {LIMIT} 行')
                row = {key: value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip() if value is not None else ''
                       for key, value in zip(keys, values) if key}
                sequence = row.get('library_seq')
                if not sequence or sequence in seen:
                    raise ValidationError(f'工作表 {sheet.title} 第 {index} 行库序号为空或重复')
                seen.add(sequence)
                row['_extra'] = {label: value.isoformat() if isinstance(value, (date, datetime)) else str(value) if value is not None else ''
                                 for label, key, value in zip(header, keys, values) if label and not key}
                rows.append(dict(row, sheet_name=sheet.title, row_index=index - 2))
            sheets[sheet.title] = rows
    finally:
        workbook.close()
    if not count:
        raise ValidationError('初始化文件没有可导入的焊口记录')
    return sheets


def artifact(ctx, key):
    item = InitializationArtifact.objects.select_related('file').get(pk=key, project=ctx.project)
    if item.actor_id != ctx.user.pk and not ctx.user.is_superuser:
        raise PermissionDenied('无权访问其他用户的待导入文件')
    return item


def preview(ctx, item, sheet=None):
    version, content = files.download(ctx, item.file_id, 1)
    try:
        sheets = read_workbook(content)
    finally:
        content.close()
    selected = sheet or next(iter(sheets))
    if selected not in sheets:
        raise ValidationError('工作表不存在')
    fields = [f for f in role_spec('InitializationWeldRow')['fields'] if f['key'] not in {'record_key', 'source_file', 'common_data', 'sheet_name', 'row_index'}]
    columns = [f['label'] for f in fields]
    extras = list(dict.fromkeys(label for row in sheets[selected] for label in row['_extra']))
    rows = [{**{f['label']: row.get(f['key'], '') for f in fields}, **row['_extra']} for row in sheets[selected][:100]]
    return {'artifactId': item.pk, 'filename': item.file.name,
            'source': 'upload', 'fileType': 'xlsx', 'confirmed': bool(item.confirmed_at),
            'totalRows': sum(len(rows) for rows in sheets.values()),
            'preview': {'sheet': selected, 'sheets': list(sheets), 'columns': columns + extras, 'rows': rows,
                        'fixedColumns': columns, 'fixedRows': rows, 'extraColumns': extras, 'extraRows': rows},
            'normalization': {'canImport': True}}


def upload(ctx, uploaded):
    assert_importable(ctx)
    if len(uploaded) != 1 or PurePath(uploaded[0].name).suffix.lower() not in {'.xlsx', '.xlsm'}:
        raise ValidationError('初始化数据一次只能上传一个 XLSX 或 XLSM 文件')
    content = uploaded[0]
    files.validate_upload(content)
    read_workbook(content)
    content.seek(0)
    source = Repository(ctx.project, ctx.user, 'DataSourceFile')
    stored = files.upload(ctx, content, table_id=source.table.pk)
    item = InitializationArtifact.objects.create(project=ctx.project, file_id=stored['id'], actor=ctx.user)
    return {'status': 'completed', 'results': [preview(ctx, item)]}


def confirm(ctx, body):
    if body.get('importMode', 'initial') != 'initial':
        raise ValidationError('初始化数据仅允许首次导入，不支持追加或覆盖')
    item = artifact(ctx, body.get('artifactId'))
    version, content = files.download(ctx, item.file_id, 1)
    try:
        sheets = read_workbook(content)
    finally:
        content.close()
    with transaction.atomic():
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        workspace = assert_importable(ctx)
        item.refresh_from_db()
        if item.confirmed_at:
            raise ValidationError('此文件已确认导入，不能重复导入')
        source = Repository(ctx.project, ctx.user, 'DataSourceFile')
        welds = Repository(ctx.project, ctx.user, 'InitializationWeldRow')
        extra = Repository(ctx.project, ctx.user, 'InitializationWeldExtraData')
        source_key = uuid4().hex
        source_row = source.save({'record_key': source_key, 'source_type': 'initialization', 'source_key': 'welds',
                     'display_name': item.file.name, 'relative_path': f'erp://files/{item.file_id}',
                     'file_size': version.size, 'sheet_names': list(sheets)}, schema_revision=source.table.revision)
        files.link(ctx, item.file_id, source_row.pk, source.binding['fields']['relative_path'])
        for rows in sheets.values():
            for row in rows:
                values = dict(row)
                custom = values.pop('_extra')
                key = uuid4().hex
                welds.save(dict(values, record_key=key, source_file=source_key), schema_revision=welds.table.revision)
                if custom:
                    extra.save({'weld': key, 'library_seq': row['library_seq'], 'custom_fields': custom}, schema_revision=extra.table.revision)
        now = timezone.now()
        workspace.initialization_imported_at = now
        workspace.save(update_fields=['initialization_imported_at'])
        item.confirmed_at = now
        item.save(update_fields=['confirmed_at'])
    return {'ok': True, 'importMode': 'initial', 'message': '初始化数据已导入；本项目不允许再次导入，请在需要时新建项目',
            'file': {'name': item.file.name, 'id': item.file_id}, 'rowCount': sum(len(rows) for rows in sheets.values())}
