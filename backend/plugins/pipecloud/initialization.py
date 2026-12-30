"""One successful initialization import per CMS application, with a private file preview."""
from platform_core.role_access import permission_read
from datetime import date, datetime
from pathlib import PurePath
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction, OperationalError
from django.utils import timezone
from platform_core.imports import open_workbook
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files
from platform_core.write_preparation import prepared_tables
from .models import Workspace, InitializationArtifact
from .services import Repository, role_spec, templates, retired_specs

LIMIT = 50000
INTERNAL_FIELDS = {'record_key', 'source_file', 'common_data', 'sheet_name', 'row_index', 'weld'}


def import_specs():
    roles = ['InitializationWeldRow', 'WeldCommonData']
    roles.extend(role for role, spec in templates().items()
                 if spec['relations'].get('weld') == 'InitializationWeldRow'
                 and role != 'InitializationWeldExtraData')
    return {role: role_spec(role) for role in roles}


def business_fields(spec):
    return [field for field in spec['fields'] if field['key'] not in INTERNAL_FIELDS]


def table_previews(rows):
    result = []
    for role, spec in import_specs().items():
        fields = business_fields(spec)
        records = []
        total = 0
        for row in rows:
            values = row if role == 'InitializationWeldRow' else row['_tables'].get(role, {})
            if role not in {'InitializationWeldRow', 'WeldCommonData'} and not values:
                continue
            total += 1
            if len(records) < 100:
                records.append({'库序号': row['library_seq'], **{f['label']: values.get(f['key'], '') for f in fields}})
        if total:
            result.append({'role': role, 'name': spec['name'], 'columns': list(dict.fromkeys(['库序号', *[f['label'] for f in fields]])),
                           'rows': records, 'total': total})
    extra_rows = [row for row in rows if row['_extra']]
    if extra_rows:
        columns = list(dict.fromkeys(label for row in extra_rows for label in row['_extra']))
        result.append({'role': 'InitializationWeldExtraData', 'name': role_spec('InitializationWeldExtraData')['name'],
                       'columns': ['库序号', *columns], 'rows': [{'库序号': row['library_seq'], **row['_extra']} for row in extra_rows[:100]],
                       'total': len(extra_rows)})
    return result


@permission_read()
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
    labels = {}
    for role, spec in import_specs().items():
        for field in business_fields(spec):
            labels.setdefault(field['label'], []).append((role, field['key']))
    aliases = {}
    for canonical, variants in COLUMN_ALIASES.items():
        label = next((name for name in [canonical, *variants] if name in labels), None)
        if label:
            aliases.update({name: labels[label] for name in [canonical, *variants]})
    aliases.update(labels)
    aliases.update({alias: labels[canonical] for alias, canonical in {
        '焊口区域': '焊接区域', '材质代码': '材质代号', '材料类型': '材质代号', '连接类型': '接头类型',
    }.items()})
    ignored_labels = {name for spec in retired_specs().values() for field in spec['fields'] for name in (field['label'], field['key'])} - set(labels)
    for canonical, variants in COLUMN_ALIASES.items():
        if canonical in ignored_labels:ignored_labels.update(variants)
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
            mapped = [target for targets in keys if targets for target in targets]
            if not mapped:
                raise ValidationError(f'工作表 {sheet.title} 没有可识别的焊口字段')
            if len(mapped) != len(set(mapped)):
                raise ValidationError(f'工作表 {sheet.title} 存在重复业务字段')
            rows = []
            for index, values in enumerate(iterator, 2):
                if all(value is None or str(value).strip() == '' for value in values):
                    continue
                count += 1
                if count > LIMIT:
                    raise ValidationError(f'初始化文件超过 {LIMIT} 行')
                tables = {}
                row = {}
                for targets, value in zip(keys, values):
                    value = value.isoformat() if isinstance(value, (date, datetime)) else str(value).strip() if value is not None else ''
                    for role, key in targets or []:
                        if role == 'InitializationWeldRow':
                            row[key] = value
                        elif value:
                            tables.setdefault(role, {})[key] = value
                row['_tables'] = tables
                sequence = row.get('library_seq')
                if sequence:
                    if sequence in seen:
                        raise ValidationError(f'工作表 {sheet.title} 第 {index} 行库序号重复')
                    seen.add(sequence)
                row['_extra'] = {label: value.isoformat() if isinstance(value, (date, datetime)) else str(value) if value is not None else ''
                                 for label, key, value in zip(header, keys, values) if label and not key and label not in ignored_labels}
                rows.append(dict(row, sheet_name=sheet.title, row_index=index - 2))
            sheets[sheet.title] = rows
    finally:
        workbook.close()
    if not count:
        raise ValidationError('初始化文件没有可导入的焊口记录')
    # Reserve all supplied identifiers first, including those in later sheets.
    # Stable traversal makes upload preview and confirmation produce the same IDs.
    counter = 0
    for rows in sheets.values():
        for row in rows:
            if row.get('library_seq'):
                continue
            while True:
                counter += 1
                sequence = f'INIT-{counter:06d}'
                if sequence not in seen:
                    break
            row['library_seq'] = sequence
            seen.add(sequence)
    for rows in sheets.values():
        for row in rows:
            row['_tables'].setdefault('WeldCommonData', {})['library_seq'] = row['library_seq']
    return sheets


def artifact(ctx, key):
    item = InitializationArtifact.objects.select_related('file').get(pk=key, project=ctx.project)
    if item.actor_id != ctx.user.pk and not ctx.user.is_superuser:
        raise PermissionDenied('无权访问其他用户的待导入文件')
    return item


def preview(ctx, item, sheet=None, *, sheets=None):
    if sheets is None:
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
                        'tables': table_previews(sheets[selected]), 'total': len(sheets[selected]),
                        'fixedColumns': columns, 'fixedRows': rows, 'extraColumns': extras, 'extraRows': rows},
            'normalization': {'canImport': True}}


def upload(ctx, uploaded):
    # Refuse a competing import before parsing or storing another large file.
    with transaction.atomic():
        try:
            Project.objects.select_for_update(nowait=True).get(pk=ctx.project.pk)
        except OperationalError as error:
            if error.args and error.args[0] in (1205, 1213, 3572):
                raise ValidationError('当前项目正在写入数据，请等待当前导入或业务操作完成，勿重复上传', code='project_busy') from error
            raise
    assert_importable(ctx)
    if len(uploaded) != 1 or PurePath(uploaded[0].name).suffix.lower() not in {'.xlsx', '.xlsm'}:
        raise ValidationError('初始化数据一次只能上传一个 XLSX 或 XLSM 文件')
    content = uploaded[0]
    files.validate_upload(content)
    sheets = read_workbook(content)
    content.seek(0)
    source = Repository(ctx.project, ctx.user, 'DataSourceFile')
    stored = files.upload(ctx, content, table_id=source.table.pk, lock_nowait=True)
    item = InitializationArtifact.objects.create(project=ctx.project, file_id=stored['id'], actor=ctx.user)
    return {'status': 'completed', 'results': [preview(ctx, item, sheets=sheets)]}


def confirm(ctx, body):
    if body.get('importMode', 'initial') != 'initial':
        raise ValidationError('初始化数据仅允许首次导入，不支持追加或覆盖')
    item = artifact(ctx, body.get('artifactId'))
    version, content = files.download(ctx, item.file_id, 1)
    try:
        sheets = read_workbook(content)
    finally:
        content.close()
    from .models import FormBinding
    from .write_preparation import prepared_bindings
    with prepared_tables(ctx.project, FormBinding.objects.filter(workspace__project=ctx.project,role__in=templates()).values_list('table_id',flat=True)), prepared_bindings(ctx.project):
        workspace = assert_importable(ctx)
        item.refresh_from_db()
        if item.confirmed_at:
            raise ValidationError('此文件已确认导入，不能重复导入')
        source = Repository(ctx.project, ctx.user, 'DataSourceFile')
        welds = Repository(ctx.project, ctx.user, 'InitializationWeldRow')
        extra = Repository(ctx.project, ctx.user, 'InitializationWeldExtraData')
        related = {}
        source_key = uuid4().hex
        source_row = source.save({'record_key': source_key, 'source_type': 'initialization', 'source_key': 'welds',
                     'display_name': item.file.name, 'relative_path': f'erp://files/{item.file_id}',
                     'file_size': version.size, 'sheet_names': list(sheets)}, schema_revision=source.table.revision)
        files.link(ctx, item.file_id, source_row.pk, source.binding['fields']['relative_path'])
        for rows in sheets.values():
            for offset in range(0, len(rows), 200):
                common_values, weld_values, batches = [], [], {}
                for row in rows[offset:offset + 200]:
                    values = dict(row)
                    custom = values.pop('_extra')
                    tables = dict(values.pop('_tables'))
                    key, common_key = uuid4().hex, uuid4().hex
                    common_values.append(dict(tables.pop('WeldCommonData'), record_key=common_key))
                    weld_values.append(dict(values, record_key=key, source_file=source_key, common_data=common_key))
                    for role, data in tables.items():
                        batches.setdefault(role, []).append(dict(data, weld=key))
                    if custom:
                        batches.setdefault('InitializationWeldExtraData', []).append(
                            {'weld': key, 'library_seq': row['library_seq'], 'custom_fields': custom})
                if 'WeldCommonData' not in related:
                    related['WeldCommonData'] = Repository(ctx.project, ctx.user, 'WeldCommonData')
                common = related['WeldCommonData']
                common.create_many(common_values, schema_revision=common.table.revision)
                welds.create_many(weld_values, schema_revision=welds.table.revision)
                for role, records in batches.items():
                    if role not in related:
                        related[role] = extra if role == 'InitializationWeldExtraData' else Repository(ctx.project, ctx.user, role)
                    repo = related[role]
                    repo.create_many(records, schema_revision=repo.table.revision)
        now = timezone.now()
        workspace.initialization_imported_at = now
        workspace.save(update_fields=['initialization_imported_at'])
        item.confirmed_at = now
        item.save(update_fields=['confirmed_at'])
    return {'ok': True, 'importMode': 'initial', 'message': '初始化数据已导入；本项目不允许再次导入，请在需要时新建项目',
            'file': {'name': item.file.name, 'id': item.file_id}, 'rowCount': sum(len(rows) for rows in sheets.values())}
