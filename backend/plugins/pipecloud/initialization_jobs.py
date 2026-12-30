"""CMS task adapter for initialization, preserving existing operational state."""
from platform_core.role_access import permission_read
import json
from uuid import uuid4
from django.core.exceptions import ValidationError
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core.form_access import resolve
from .services import Repository, role_spec

FILTER_KEYS = {'prefabWeldArea', 'prefabMaterialType', 'autoJointType', 'autoWallThickness', 'autoDiameter', 'autoSegmentNo'}


@permission_read()
def authorize(ctx, payload):
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    if not isinstance(payload, dict) or set(payload) - {'fillMaterialUnits', 'initializationFilters'}:
        raise ValidationError('初始化参数无效')
    if type(payload.get('fillMaterialUnits', True)) is not bool:
        raise ValidationError('材料单位补全参数必须为布尔值')
    filters = payload.get('initializationFilters', {})
    if not isinstance(filters, dict) or set(filters) - FILTER_KEYS or any(type(value) is not bool for value in filters.values()):
        raise ValidationError('初始化过滤参数无效')
    for role in ('DataSourceFile', 'WeldLibraryRow'):
        repo = Repository(ctx.project, ctx.user, role)
        resolve(ctx.project, repo.table.pk, write=True)


def execute(job, payload):
    import pandas as pd
    from .initialization_algorithms import _auto_weld_dataframe, _fill_material_units, _coerce_filter_columns, _drop_empty_segment_no
    from .algorithms.initialization.init_config import PREFAB_WELD_FILTERS, AUTO_WELD_FILTERS, COLUMNS
    from .algorithms.initialization.data_utils import filter_data
    from .algorithms.initialization.weld_library_maintenance import build_unified_weld_library, apply_extra_pipe_material_qty, ensure_priority_column
    job.checkpoint(5, '读取初始化表单')
    ctx = job.context
    authorize(ctx, payload)
    repo = Repository(ctx.project, ctx.user, 'InitializationWeldRow')
    if repo.table.rows.count() > 50000:
        raise ValidationError('初始化记录超过 50000 条')
    rows = repo.rows(limit=50001)
    if not rows:
        raise ValidationError('请先导入初始化焊口数据')
    labels = {f['key']: f['label'] for f in role_spec('InitializationWeldRow')['fields']}
    frame = pd.DataFrame([{labels[key]: value for key, value in row['values'].items()} for row in rows])
    if payload.get('fillMaterialUnits', True):
        frame = _fill_material_units(frame)
    enabled = {**dict.fromkeys(FILTER_KEYS, True), **payload.get('initializationFilters', {})}
    prefab_keys = {COLUMNS['weld_area']: 'prefabWeldArea', COLUMNS['material_type']: 'prefabMaterialType'}
    auto_keys = {COLUMNS['joint_type']: 'autoJointType', COLUMNS['thickness']: 'autoWallThickness', COLUMNS['diameter']: 'autoDiameter'}
    prefab_filters = {key: value for key, value in PREFAB_WELD_FILTERS.items() if enabled[prefab_keys[key]]}
    auto_filters = {key: value for key, value in AUTO_WELD_FILTERS.items() if enabled[auto_keys[key]]}
    prefab, _ = filter_data(_coerce_filter_columns(frame, prefab_filters), prefab_filters)
    if prefab is None or prefab.empty:
        raise ValidationError('没有满足可预制规则的焊口，请检查数据与过滤条件')
    job.checkpoint(20, '按过滤条件进行自动焊划分')
    auto, _ = filter_data(_coerce_filter_columns(prefab, auto_filters), auto_filters)
    if enabled['autoSegmentNo']:
        auto = _drop_empty_segment_no(auto)
    auto = _auto_weld_dataframe(auto)
    library = build_unified_weld_library(prefab, auto)
    library, _ = apply_extra_pipe_material_qty(library)
    library = ensure_priority_column(library)
    records = json.loads(library.to_json(orient='records'))
    job.checkpoint(60, '写入预制焊口表单')
    # Lock and fencing token cover all writes together: no half-built library on
    # cancellation, lost lease, permission change or field validation failure.
    from .write_preparation import prepared_business_writes
    with job.atomic(), prepared_business_writes(ctx):
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        source = Repository(ctx.project, ctx.user, 'DataSourceFile')
        output = Repository(ctx.project, ctx.user, 'WeldLibraryRow')
        source_rows = source.rows(limit=50001, filters={'source_type': 'library', 'source_key': 'weld-library'})
        selected = next((row for row in source_rows if row['values'].get('source_type') == 'library' and row['values'].get('source_key') == 'weld-library'), None)
        source_key = selected['values']['record_key'] if selected else uuid4().hex
        if not selected:
            source.save({'record_key': source_key, 'source_type': 'library', 'source_key': 'weld-library',
                         'display_name': '预制焊口库', 'relative_path': f'erp://forms/{output.table.pk}'}, schema_revision=source.table.revision)
        previous = {row['values']['library_seq']: row for row in output.rows(limit=50001)}
        keys = {f['label']: f['key'] for f in role_spec('WeldLibraryRow')['fields']}
        protected = {'material_arrival_status', 'material_anti_corrosion_status', 'material_cutting_status', 'completed_flag', 'priority'}
        pending = []
        for index, record in enumerate(records):
            values = {keys[label]: value for label, value in record.items() if label in keys and keys[label] not in {'record_key', 'source_file', 'common_data'}}
            old = previous.get(values['library_seq'])
            if old:
                for key in protected:
                    if key in old['values']:
                        values[key] = old['values'][key]
            values.update(source_file=source_key, sheet_name='预制焊口', row_index=index)
            pending.append({'values': values, 'id': old['id'] if old else None,
                            'revision': old['revision'] if old else None})
        for _ in output.save_batches(pending, schema_revision=output.table.revision):
            pass
        job.complete({'weld_count': len(records), 'prefab_filter_count': len(prefab), 'auto_weld_count': len(auto)})
    return {}
