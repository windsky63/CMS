"""Dataframe adapters for copied business algorithms, using CMS form contracts."""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from types import SimpleNamespace
from uuid import uuid4
import json
from django.core.exceptions import ValidationError
from django.db import transaction as django_transaction
from django.utils import timezone
from pipecloud.models import Project
from platform_core.form_access import resolve
from platform_core.record_context import mutation
from platform_core import record_lifecycle
from .services import Repository, role_spec
from .arrivals import decimal, movement

INTERNAL = {'record_key', 'source_file', 'common_data', 'sheet_name', 'row_index'}
LIBRARIES = {'weld-library': 'WeldLibraryRow', 'pipe-library': 'PipeMaterialRow', 'anti-pipe-library': 'PipeMaterialRow',
             'fitting-library': 'FittingMaterialRow', 'anti-fitting-library': 'FittingMaterialRow'}
WRITE_ROLES = ('DataSourceFile', 'WeldLibraryRow', 'PipeMaterialRow', 'FittingMaterialRow', 'MaterialStockMovement',
               'WeldPreScheduleRow', 'MaterialMatchDetailRow', 'WeldStatusRow', 'MasterScheduleRow')
_current = ContextVar('pipecloud_form_frames', default=None)


@contextmanager
def session(ctx, job=None, action='material_lock', write_roles=WRITE_ROLES):
    current = SimpleNamespace(ctx=ctx, job=job, action=action, operation=uuid4().hex, cached={}, snapshots={}, bindings={}, source_key=None, writing=False, write_roles=write_roles)
    token = _current.set(current)
    try:
        with ExitStack() as stack:
            current.stack = stack
            yield
    finally:
        _current.reset(token)


def state():
    current = _current.get()
    if current is None: raise RuntimeError('Business form adapter requires an authorized application context')
    return current


def repo(role):
    current = state()
    return Repository(current.ctx.project, current.ctx.user, role)


def read(role):
    current = state(); target = repo(role)
    if role not in current.cached:
        if target.table.rows.count() > 50000: raise ValidationError('业务表单超过单次计算上限，请缩小数据范围')
        current.snapshots[target.table.pk] = (target.table.revision, tuple(target.table.rows.order_by('pk').values_list('pk', 'revision')))
        current.bindings[role] = (target.table.pk, dict(target.binding['fields']))
        current.cached[role] = target.rows(limit=50001)
    return current.cached[role]


def ensure_project_tables(project):
    if project.pk != state().ctx.project.pk: raise ValidationError('业务项目与当前 CMS 应用不一致')


@contextmanager
def using_project_tables(project):
    ensure_project_tables(project)
    yield


class _Transactions:
    @contextmanager
    def atomic(self):
        current = state()
        if not current.writing:
            current.stack.enter_context(current.job.atomic() if current.job else django_transaction.atomic())
            current.writing = True
            targets = [repo(role) for role in current.write_roles]
            owners = {current.ctx.project.pk}
            for target in targets: owners.add(resolve(current.ctx.project, target.table.pk, write=True).project_id)
            from pipecloud.models import BusinessTable
            owners.update(BusinessTable.objects.filter(pk__in=current.snapshots).values_list('project_id', flat=True))
            list(Project.objects.select_for_update().filter(pk__in=owners).order_by('pk'))
            from .write_preparation import prepared_business_writes
            current.stack.enter_context(prepared_business_writes(current.ctx))
            for target in targets:
                if repo(target.role).table.pk != target.table.pk: raise ValidationError('表单绑定已变化，请刷新后重试')
            for role, (table_id, mapping) in current.bindings.items():
                active = repo(role)
                if active.table.pk != table_id or active.binding['fields'] != mapping:
                    raise ValidationError('表单字段映射已变化，请重新计算')
            for identity, (revision, rows) in current.snapshots.items():
                table = BusinessTable.objects.get(pk=identity)
                if table.revision != revision or tuple(table.rows.order_by('pk').values_list('pk', 'revision')) != rows:
                    raise ValidationError('计算期间业务数据已变化，请重新执行；当前未写入库存或计划')
        yield


transaction = _Transactions()


def _dataframe(role, rows):
    import pandas as pd
    fields = [field for field in role_spec(role)['fields'] if field['key'] not in INTERNAL]
    return pd.DataFrame([{field['label']: row['values'].get(field['key']) for field in fields} for row in rows], columns=[field['label'] for field in fields])


def _model_dataframe(role, project, **filters):
    ensure_project_tables(project)
    rows = read(role)
    for key, value in filters.items():
        if key == 'source_file__source_key':
            keys = {row['values']['record_key'] for row in read('DataSourceFile') if row['values'].get('source_key') == value}
            rows = [row for row in rows if row['values'].get('source_file') in keys]
        else:
            rows = [row for row in rows if row['values'].get(key) == value]
    return _dataframe(role, rows)


def _source_dataframe(project, source_type, source_key, role, sheet_name=None):
    ensure_project_tables(project)
    sources = [row for row in read('DataSourceFile') if row['values'].get('source_type') == source_type and row['values'].get('source_key') == source_key]
    if not sources: return _dataframe(role, []), None, ''
    selected = sources[-1]
    rows = [row for row in read(role) if row['values'].get('source_file') == selected['values']['record_key']]
    sheet = sheet_name or (rows[0]['values'].get('sheet_name') if rows else '')
    if sheet_name: rows = [row for row in rows if row['values'].get('sheet_name') == sheet_name]
    return _dataframe(role, rows), SimpleNamespace(**selected['values'], pk=selected['id']), sheet


def _source(source_type, source_key, name, path):
    target = repo('DataSourceFile')
    sources = target.rows(limit=50001, filters={'source_type': source_type, 'source_key': source_key})
    found = next((row for row in sources if row['values'].get('source_type') == source_type and row['values'].get('source_key') == source_key), None)
    if found: return found['values']['record_key']
    key = f'computed:{uuid4().hex}'
    target.save({'record_key': key, 'source_type': source_type, 'source_key': source_key, 'display_name': name,
                 'relative_path': path}, schema_revision=target.table.revision, source='pipecloud.compute')
    return key


def _identifier(value):
    return str(value).strip() if value is not None else ''


def _write_frame(role, source_key, sheet, frame, remove_stale=True):
    target = repo(role); current = state()
    fields = {field['label']: field['key'] for field in role_spec(role)['fields'] if field['key'] not in INTERNAL}
    identity = {'PipeMaterialRow': 'pipe_no', 'FittingMaterialRow': 'material_code', 'WeldLibraryRow': 'library_seq', 'WeldPreScheduleRow': 'library_seq'}.get(role, 'row_index')
    existing = [row for row in target.rows(limit=50001, filters={'source_file': source_key}) if (row['values'].get('sheet_name') or 'Sheet1') == (sheet or 'Sheet1')]
    by_key = {_identifier(row['values'].get(identity)): row for row in existing}
    used = set()
    pending, old_rows = [], []
    for index, record in enumerate(json.loads(frame.to_json(orient='records'))):
        values = {fields[label]: value for label, value in record.items() if label in fields}
        values.update(source_file=source_key, sheet_name=sheet, row_index=index)
        key = _identifier(values.get(identity))
        if key in used: raise ValidationError('计算结果中存在重复业务标识，未保存结果')
        used.add(key); old = by_key.get(key)
        if role in ('PipeMaterialRow', 'FittingMaterialRow') and not old:
            raise ValidationError('计算引用的库存记录已变化，不能重新创建库存')
        pending.append({'values': values, 'id': old['id'] if old else None, 'revision': old['revision'] if old else None})
        old_rows.append(old)
    source = 'pipecloud.inventory' if role in ('PipeMaterialRow', 'FittingMaterialRow') else 'pipecloud.compute'
    for row, item, old in zip(target.save_batches(pending, schema_revision=target.table.revision, source=source), pending, old_rows):
        values = item['values']
        if role in ('PipeMaterialRow', 'FittingMaterialRow'):
            quantity_field = 'remaining_length' if role == 'PipeMaterialRow' else 'stock_qty'
            delta = decimal(values.get(quantity_field)) - decimal(old['values'].get(quantity_field))
            if delta and current.source_key:
                movement(current.ctx, SimpleNamespace(source_key=current.source_key, pk=f'{current.action}:{current.operation}'), target, row, delta, current.action)
    if remove_stale:
        for key, old in by_key.items():
            if key not in used:
                with mutation(current.ctx.user, current.ctx.project, source='pipecloud.compute'):
                    record_lifecycle.delete(current.ctx.project, current.ctx.user, target.table.pk, old['id'], old['revision'])


def _sync_library_dataframe(project, source_key, display_name, dataframe, differential=False):
    ensure_project_tables(project)
    with transaction.atomic():
        role = LIBRARIES[source_key]
        source_identity = _source('library', source_key, display_name, f'erp://library/{source_key}')
        existing = repo(role).rows(limit=50001, filters={'source_file': source_identity})
        sheet = existing[0]['values'].get('sheet_name') if existing else 'Sheet1'
        _write_frame(role, source_identity, sheet or 'Sheet1', dataframe, remove_stale=role == 'WeldLibraryRow')


def sync_dataframes(project, source_type, source_key, display_name, path, frames, models, **kwargs):
    ensure_project_tables(project)
    with transaction.atomic():
        identity = _source(source_type, source_key, display_name, f'erp://results/{source_key}')
        state().source_key = identity
        for sheet, frame in frames.items():
            _write_frame(models.get(sheet, models.get('*')), identity, sheet, frame)


def _sync_weld_status_values(project, rows):
    ensure_project_tables(project)
    combined = {}
    for values in rows:
        combined.setdefault(values['library_seq'], {}).update(values)
    for role in ('WeldStatusRow', 'WeldLibraryRow', 'MasterScheduleRow'):
        target = repo(role); existing = {row['values'].get('library_seq'): row for row in target.rows(limit=50001)}
        pending = []
        for values in combined.values():
            old = existing.get(values['library_seq'])
            if not old and role != 'WeldStatusRow': continue
            pending.append({'values': values, 'id': old['id'] if old else None, 'revision': old['revision'] if old else None})
        for _ in target.save_batches(pending, schema_revision=target.table.revision): pass


def _completed_anti_corrosion_resources(project):
    ensure_project_tables(project)
    pipes, fittings = set(), set()
    for row in read('AntiCorrosionMaterialOrderRow'):
        values = row['values']; area = decimal(values.get('commission_area'))
        if area <= 0 or area != decimal(values.get('completed_area')): continue
        if '管子' in str(values.get('material_type')): pipes.add(str(values.get('matched_resource') or '').strip())
        elif '管件法兰' in str(values.get('material_type')): fittings.add(str(values.get('material_code') or '').strip())
    return pipes, fittings


def _set_no_anti_corrosion_placeholders(project, library_seqs):
    ensure_project_tables(project); target = repo('MasterScheduleRow'); count = 0
    pending = []
    for row in target.rows(limit=50001, filters={'library_seq__in': list(library_seqs)}):
        if row['values'].get('library_seq') in library_seqs:
            pending.append({'id': row['id'], 'revision': row['revision'],
                            'values': {'anti_corrosion_order_no': '/', 'anti_corrosion_date': '/'}})
            count += 1
    for _ in target.save_batches(pending, schema_revision=target.table.revision): pass
    return count
