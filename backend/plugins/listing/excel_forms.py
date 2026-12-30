"""Excel-to-form drafts and resumable creation through the public form and job services."""
from platform_core.role_access import permission_read
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import PurePosixPath
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.utils import timezone
from pipecloud.models import ApplicationMenu, BusinessTable, FormPresentation, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.imports import open_workbook
from platform_core.record_context import mutation
from platform_core.role_access import require
from platform_core import jobs
from .models import ExcelFormPlan

MAX_ROWS, MAX_COLUMNS = 5000, 79
KINDS = {'text', 'number', 'integer', 'money', 'date', 'datetime', 'boolean'}
TRUE, FALSE = {'是', 'true', 'yes'}, {'否', 'false', 'no'}


@permission_read()
def authorize(ctx, import_data=False):
    for code in ('project.view', 'project.edit', 'form.view', 'form.design'):
        require(ctx.user, ctx.project, code, whole=True)
    if import_data: require(ctx.user, ctx.project, 'form.record.create', whole=True)


def owned(ctx, plan_id):
    plan = ExcelFormPlan.objects.get(pk=plan_id, project=ctx.project)
    if plan.actor_id != ctx.user.pk: raise PermissionDenied('导入预览不属于当前账号')
    return plan


def cell_value(cell):
    if cell.data_type == 'f': raise ValidationError('工作表含公式，请先在 Excel 中转换为值后导入')
    if cell.data_type == 'e': raise ValidationError(f'工作表含错误值：{cell.coordinate}')
    value = cell.value
    if isinstance(value, datetime):
        if value.time() == datetime.min.time(): return value.date().isoformat()
        if value.tzinfo is None: value = timezone.make_aware(value, timezone.get_default_timezone())
        return value.isoformat()
    if isinstance(value, date): return value.isoformat()
    if type(value) in (int, float) and re.fullmatch(r'0{2,}', cell.number_format or ''):
        return str(int(value)).zfill(len(cell.number_format))
    if value is not None and not isinstance(value, (str, bool, int, float)):
        return str(value)
    return value


def infer(label, values):
    values = [value for value in values if value is not None and value != '']
    if not values: return 'text'
    if all(type(value) is bool or isinstance(value, str) and value.strip().lower() in TRUE | FALSE for value in values): return 'boolean'
    if all(isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value) for value in values): return 'date'
    if all(isinstance(value, str) and re.match(r'^\d{4}-\d{2}-\d{2}T', value) for value in values): return 'datetime'
    if any(word in label for word in ('编号', '代码', '编码', '电话', '手机', '身份证', '邮编')): return 'text'
    if any(isinstance(value, str) and (re.match(r'^0\d', value.strip()) or re.fullmatch(r'\d{16,}', value.strip())) for value in values): return 'text'
    try:
        if any(type(value) is bool for value in values): return 'text'
        numbers = [Decimal(str(value)) for value in values]
        if not all(value.is_finite() for value in numbers): return 'text'
        if all(value == value.to_integral_value() and -(2**63) <= value < 2**63 for value in numbers): return 'integer'
        return 'number'
    except (InvalidOperation, ValueError, TypeError): return 'text'


def preview(ctx, content, sheet_name=None, header_row=1):
    authorize(ctx)
    if content is None or PurePosixPath(content.name).suffix.lower() != '.xlsx': raise ValidationError('请选择 .xlsx 格式的 Excel 文件')
    if content.size > 10 * 1024 * 1024: raise ValidationError('Excel 文件不能超过 10 MB')
    if type(header_row) is not int or not 1 <= header_row <= 100: raise ValidationError('表头行须为 1 至 100 的整数')
    book = open_workbook(content)
    try:
        sheets = book.sheetnames
        if not sheets or sheet_name and sheet_name not in sheets: raise ValidationError('请选择有效工作表')
        sheet = book[sheet_name or sheets[0]]
        # Some spreadsheet exporters declare a smaller dimension than the cells
        # actually present. Read the actual cell stream rather than truncating it.
        sheet.reset_dimensions()
        header_cells = next(sheet.iter_rows(min_row=header_row, max_row=header_row), ())
        headers = [str(cell_value(cell) if cell.value is not None else '').strip() for cell in header_cells]
        while headers and not headers[-1]: headers.pop()
        if len(headers) > MAX_COLUMNS: raise ValidationError(f'工作表最多支持 {MAX_COLUMNS} 列，另自动生成一列记录编号')
        if not headers or any(not value or len(value) > 120 for value in headers) or len(set(headers)) != len(headers):
            raise ValidationError('表头名称不能为空、重复或超过 120 字，请调整表头行')
        rows = []
        for number, cells in enumerate(sheet.iter_rows(min_row=header_row+1), header_row+1):
            if number > header_row + MAX_ROWS: raise ValidationError(f'工作表最多支持 {MAX_ROWS} 行数据')
            values = [cell_value(cell) for cell in cells]
            if not any(value is not None and value != '' for value in values): continue
            if any(value is not None and value != '' for value in values[len(headers):]): raise ValidationError(f'第 {number} 行存在未命名的列')
            rows.append({'number': number, 'values': values[:len(headers)] + [None] * max(0, len(headers)-len(values))})
        if len(json.dumps(rows, ensure_ascii=False, allow_nan=False).encode()) > 2 * 1024 * 1024: raise ValidationError('工作表数据超过 2 MB，请拆分后导入')
        key_label = '记录编号'
        while key_label in headers: key_label = '系统' + key_label
        fields = [{'key': 'record_code', 'label': key_label, 'type': 'text', 'required': True, 'unique': True}]
        for index, header in enumerate(headers):
            fields.append({'key': f'column_{index+1}', 'label': header, 'type': infer(header, [row['values'][index] for row in rows]), 'required': False, 'unique': False})
        plan = ExcelFormPlan.objects.create(project=ctx.project, actor=ctx.user, filename=PurePosixPath(content.name.replace('\\', '/')).name[:240],
            sheet=sheet.title, headers=headers, fields=fields, rows=rows)
        return {**payload(plan), 'sheets': sheets}
    finally: book.close()


def payload(plan):
    return {'id': plan.pk, 'filename': plan.filename, 'sheet': plan.sheet, 'fields': plan.fields,
        'headers': plan.headers, 'total': len(plan.rows), 'sample': [row['values'] for row in plan.rows[:5]],
        'status': plan.status, 'table_id': plan.table_id, 'error': plan.error}


def parent_node(project, parent_id):
    menu = ApplicationMenu.objects.filter(project=project).first()
    if not parent_id: return None
    def find(nodes, depth=0):
        for node in nodes:
            if node['id'] == parent_id and node['kind'] == 'group':
                if depth >= 8: raise ValidationError('目标层级已超过菜单深度限制')
                return node
            found = find(node.get('children', []), depth+1)
            if found is not None: return found
    result = find(menu.nodes if menu else [])
    if result is None: raise ValidationError('目标层级已移除，请重新选择')
    return result


def normalized_rows(plan, fields):
    for index, row in enumerate(plan.rows, 1):
        result = {'record_code': f'EXCEL-{index:06d}'}
        for field, value in zip(fields[1:], row['values']):
            if field['type'] == 'boolean' and value is not None and value != '':
                raw = str(value).strip().lower()
                if raw in TRUE | {'1'}: value = True
                elif raw in FALSE | {'0'}: value = False
            if field['type'] == 'datetime' and isinstance(value, str):
                try:
                    parsed = datetime.fromisoformat(value)
                    if parsed.tzinfo is None: value = timezone.make_aware(parsed, timezone.get_default_timezone()).isoformat()
                except ValueError: pass
            try: result[field['key']] = forms.normalize(field, value)
            except (ValueError, ValidationError) as exc: raise ValidationError(f'第 {row["number"]} 行，{field["label"]}：{exc}') from exc
        yield result


def options(ctx, plan, body):
    authorize(ctx, body.get('import_data', True))
    if type(body.get('import_data', True)) is not bool: raise ValidationError('同时导入数据选项无效')
    name, fields = body.get('name'), body.get('fields')
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120: raise ValidationError('请填写 1 至 120 字的表单名称')
    if not isinstance(fields, list) or len(fields) != len(plan.fields): raise ValidationError('字段数量与 Excel 不一致')
    for index, field in enumerate(fields):
        if not isinstance(field, dict) or set(field) - {'key', 'label', 'type', 'required', 'unique'} or field.get('key') != plan.fields[index]['key']:
            raise ValidationError('字段来源无效，不能替换 Excel 列')
        if index == 0 and field != plan.fields[0]: raise ValidationError('自动生成的记录编号不能修改')
        if field.get('type') not in KINDS or type(field.get('required')) is not bool or field.get('unique') is not (index == 0):
            raise ValidationError('字段类型或约束无效')
    fields = forms.validate_fields(ctx.project, fields)
    parent_id = body.get('parent_id') or ''
    if not isinstance(parent_id, str): raise ValidationError('目标层级无效')
    parent_node(ctx.project, parent_id)
    if body.get('import_data', True):
        for _ in normalized_rows(plan, fields): pass
    return {'name': name.strip(), 'fields': fields, 'import_data': body.get('import_data', True), 'parent_id': parent_id}


@transaction.atomic
def submit(ctx, plan_id, body):
    plan = owned(ctx, plan_id)
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    plan = ExcelFormPlan.objects.select_for_update().get(pk=plan.pk)
    selected = options(ctx, plan, body)
    if plan.status == 'completed':
        if selected != plan.options: raise ValidationError('该预览已经完成创建，请重新上传以创建其他表单')
        if not plan.table_id: raise ValidationError('已创建的表单已删除，请重新上传')
        return {'table_id': plan.table_id, 'completed': True}
    from platform_core.models import Job
    active = Job.objects.filter(project=ctx.project, actor=ctx.user, kind='listing.excel_form',
        payload__plan_id=plan.pk, status__in=['queued', 'running']).order_by('id').first()
    if active:
        if selected != plan.options: raise ValidationError('创建任务执行中，请勿修改预览')
        plan.job = active; plan.save(update_fields=['job'])
        return {'job': active}
    if plan.table_id and (selected['name'] != plan.options['name'] or selected['fields'] != plan.options['fields']):
        raise ValidationError('表单已创建，请保持原字段重试；修改结构请进入表单设计')
    if not plan.table_id and BusinessTable.objects.filter(project=ctx.project, name=selected['name']).exists(): raise ValidationError('当前应用已有同名表单，请使用新名称')
    plan.options = selected; plan.status = 'queued'; plan.error = ''; plan.attempts += 1; plan.save()
    job = jobs.enqueue(ctx, 'listing.excel_form', {'plan_id': plan.pk}, key=f'excel-form-{plan.pk}-{plan.attempts}')
    plan.job = job; plan.save(update_fields=['job'])
    return {'job': job}


def authorize_job(ctx, body):
    if set(body) != {'plan_id'} or type(body['plan_id']) is not int: raise ValidationError('Excel 建表任务参数无效')
    plan = owned(ctx, body['plan_id'])
    authorize(ctx, plan.options.get('import_data', True))
    if not plan.options: raise ValidationError('请先确认建表预览')
    return plan


def execute(job, body):
    job.check(); ctx = job.context
    plan = authorize_job(ctx, body)
    lock = f'erp_excel_{connection.settings_dict["NAME"]}_{plan.pk}'[:64]
    with connection.cursor() as cursor:
        cursor.execute('SELECT GET_LOCK(%s, 0)', [lock])
        if cursor.fetchone()[0] != 1: raise ValidationError('表单创建任务正在执行，请稍后重试')
    try:
        if plan.status == 'completed': return {'table_id': plan.table_id, 'rows': len(plan.rows) if plan.options['import_data'] else 0}
        selected = plan.options
        parent_node(ctx.project, selected['parent_id'])
        job.checkpoint(10, '创建表单和输入控件')
        if plan.table_id:
            table = plan.table
            if table.name != selected['name'] or table.fields != selected['fields'] or table.revision != 1 or table.rows.exists():
                raise ValidationError('新表单已被编辑，已停止重试，避免覆盖已有结构或数据')
            storage.sync_structure(table)
            BusinessTable.objects.filter(pk=table.pk).update(schema_busy=False)
        else:
            def bind(table):
                plan.table = table; plan.status = 'creating'; plan.save(update_fields=['table', 'status'])
            with mutation(ctx.user, ctx.project, source='excel_form'):
                table = forms.save_definition(ctx.project, {'name': selected['name'], 'fields': selected['fields']}, creation_callback=bind)
        job.checkpoint(35, '校验并导入 Excel 数据')
        with transaction.atomic(), mutation(ctx.user, ctx.project, source='excel_form'):
            Project.objects.select_for_update().get(pk=ctx.project.pk)
            table.refresh_from_db()
            if table.revision != 1 or table.fields != selected['fields'] or table.rows.exists(): raise ValidationError('表单已变化，已停止导入以保护已有数据')
            count = 0
            if selected['import_data']:
                from platform_core import data
                context = data.DataContext(ctx.user, ctx.project, 'excel_form')
                from itertools import islice
                from platform_core.write_preparation import prepared_writes
                rows = iter(normalized_rows(plan, selected['fields']))
                with prepared_writes(ctx.project, [table.pk]):
                    while True:
                        chunk = list(islice(rows, 200))
                        if not chunk: break
                        data.batch(context, table.pk, {'schemaRevision': 1,
                            'records': [{'values': values} for values in chunk]})
                        count += len(chunk); job.check()
            columns = [field['key'] for field in selected['fields'][1:]]
            FormPresentation.objects.create(table=table, columns=columns, title_field=columns[0])
            menu, _ = ApplicationMenu.objects.get_or_create(project=ctx.project)
            nodes = menu.nodes
            parent = parent_node(ctx.project, selected['parent_id'])
            if parent is not None:
                def insert(items):
                    for node in items:
                        if node['id'] == selected['parent_id']: return node['children']
                        result = insert(node.get('children', []))
                        if result is not None: return result
                target = insert(nodes)
            else: target = nodes
            node = {'id': f'form-{table.pk}', 'kind': 'form', 'name': table.name, 'table_id': table.pk, 'icon': 'document'}
            position = next((i for i, item in enumerate(target) if item['kind'] == 'group'), len(target))
            target.insert(position, node)
            from pipecloud.views.application import validate_menu
            from platform_core.form_access import accessible
            menu.nodes = validate_menu(nodes, set(accessible(ctx.project).values_list('pk', flat=True)))
            menu.revision += 1; menu.save()
            plan.status = 'completed'; plan.completed_at = timezone.now(); plan.error = ''; plan.save(update_fields=['status', 'completed_at', 'error'])
            result = {'table_id': table.pk, 'rows': count, 'name': table.name}
            job.complete(result)
        return result
    except Exception as exc:
        ExcelFormPlan.objects.filter(pk=plan.pk).exclude(status='completed').update(status='needs_attention', error=str(exc)[:2000])
        raise
    finally:
        with connection.cursor() as cursor: cursor.execute('SELECT RELEASE_LOCK(%s)', [lock])
