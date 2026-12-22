"""Copied PipeCloud matching logic; persistence uses authorized CMS form adapters."""
import re
import pandas as pd
from .form_frames import transaction
from .algorithms.cutting import weld_pre_schedule_matcher as pre_matcher
from .algorithms.cutting.cutting_config import MATCHED_STATUS, STATUS_COL
from .algorithms.welding.weld_config import COLUMNS
from .algorithms.arrival.material_library_maintenance import (ANTI_CORROSION_STOCK_QTY_COL, COATED_LOCKED_QTY_COL, LOCKED_QTY_COL, STOCK_QTY_COL, UNCOATED_LOCKED_QTY_COL)
from .form_frames import (_source_dataframe, _model_dataframe, _sync_library_dataframe,
    _completed_anti_corrosion_resources, _set_no_anti_corrosion_placeholders,
    _sync_weld_status_values, ensure_project_tables, using_project_tables, sync_dataframes)
WeldLibraryRow='WeldLibraryRow'
PipeMaterialRow='PipeMaterialRow'
FittingMaterialRow='FittingMaterialRow'
WeldPreScheduleRow='WeldPreScheduleRow'
MaterialMatchDetailRow='MaterialMatchDetailRow'
PRE_SCHEDULE_MODELS={'*':WeldPreScheduleRow,'材料匹配明细':MaterialMatchDetailRow}
RELEASED_MATERIAL_STATUS='已释放材料'
RELEASED_MATERIAL_REASON='用户释放材料锁定'

def _ensure_weld_material_status_columns(dataframe):
    dataframe = dataframe.copy()
    for column in (
        COLUMNS['material_arrival_status'],
        COLUMNS['material_anti_corrosion_status'],
        COLUMNS['material_cutting_status'],
    ):
        if column not in dataframe.columns:
            dataframe[column] = False
        else:
            dataframe[column] = pre_matcher._to_bool_series(dataframe[column]).astype(bool)
    return dataframe

def _number_value(value):
    number = pd.to_numeric(value, errors='coerce')
    return float(number) if pd.notna(number) else 0.0

def _add_inventory_value(dataframe, index, column, delta, precision=3):
    value = round(_number_value(dataframe.at[index, column]) + float(delta), precision)
    dataframe.at[index, column] = f'{value:g}'

def _apply_locked_quantity_deltas(before_df, after_df, is_pipe, track_corrosion=False):
    """Move quantities removed by matching into the explicit locked counter."""
    out = after_df.copy()
    if out.empty:
        return out
    if not track_corrosion and LOCKED_QTY_COL not in out.columns:
        out[LOCKED_QTY_COL] = 0
    if track_corrosion:
        for column in (COATED_LOCKED_QTY_COL, UNCOATED_LOCKED_QTY_COL):
            if column not in out.columns:
                out[column] = 0
    if is_pipe:
        for index in out.index.intersection(before_df.index):
            before = _number_value(before_df.at[index, pre_matcher.REMAINING_LENGTH_COL])
            after = _number_value(out.at[index, pre_matcher.REMAINING_LENGTH_COL])
            if before > after:
                delta = before - after
                if track_corrosion:
                    anti_available = _number_value(out.at[index, ANTI_CORROSION_STOCK_QTY_COL]) if ANTI_CORROSION_STOCK_QTY_COL in out else 0
                    coated_delta = min(anti_available, delta)
                    uncoated_delta = delta - coated_delta
                    if coated_delta > 0:
                        _add_inventory_value(out, index, COATED_LOCKED_QTY_COL, coated_delta)
                        out.at[index, ANTI_CORROSION_STOCK_QTY_COL] = f'{round(anti_available - coated_delta, 3):g}'
                    if uncoated_delta > 0:
                        _add_inventory_value(out, index, UNCOATED_LOCKED_QTY_COL, uncoated_delta)
                else:
                    _add_inventory_value(out, index, LOCKED_QTY_COL, delta)
        return out
    for index in out.index.intersection(before_df.index):
        before = _number_value(before_df.at[index, STOCK_QTY_COL])
        after = _number_value(out.at[index, STOCK_QTY_COL])
        if before > after:
            delta = before - after
            anti_available = _number_value(out.at[index, ANTI_CORROSION_STOCK_QTY_COL]) if ANTI_CORROSION_STOCK_QTY_COL in out else 0
            if track_corrosion:
                coated_delta = min(anti_available, delta)
                uncoated_delta = delta - coated_delta
                if coated_delta > 0:
                    _add_inventory_value(out, index, COATED_LOCKED_QTY_COL, coated_delta)
                    out.at[index, ANTI_CORROSION_STOCK_QTY_COL] = f'{round(anti_available - coated_delta, 3):g}'
                if uncoated_delta > 0:
                    _add_inventory_value(out, index, UNCOATED_LOCKED_QTY_COL, uncoated_delta)
            else:
                _add_inventory_value(out, index, LOCKED_QTY_COL, delta)
    return out

def _corroded_anti_material_library_seqs(detail_df, anti_pipe_df, anti_fitting_df):
    if detail_df is None or detail_df.empty:
        return set()
    pipe_stock = {}
    for _, row in anti_pipe_df.iterrows():
        resource = str(row.get(pre_matcher.PIPE_UNIQUE_CODE_COL, '') or '').strip()
        pipe_stock[resource] = _number_value(row.get(ANTI_CORROSION_STOCK_QTY_COL, 0))
    fitting_stock = {
        str(row.get(pre_matcher.MATERIAL_CODE_COL, '') or '').strip(): _number_value(
            row.get(ANTI_CORROSION_STOCK_QTY_COL, 0)
        )
        for _, row in anti_fitting_df.iterrows()
    }
    readiness = {}
    for detail in detail_df.fillna('').to_dict('records'):
        seq = str(detail.get(COLUMNS['library_seq'], '') or '').strip()
        if not seq:
            continue
        material_type = str(detail.get(pre_matcher.MATCH_TYPE_COL, '') or '')
        if not material_type.startswith(pre_matcher.ANTI_CORROSION_POOL):
            continue
        matched = str(detail.get(pre_matcher.MATCH_RESULT_COL, '') or '').strip() == MATCHED_STATUS
        ready = matched
        if '管子' in material_type:
            resource = str(detail.get(pre_matcher.MATCHED_RESOURCE_COL, '') or '').strip()
            demand_qty = _number_value(detail.get('需求数量'))
            consumed_qty = _parse_pipe_consumption_from_reason(
                detail.get(pre_matcher.MATCH_REASON_COL, ''), demand_qty
            )
            available = pipe_stock.get(resource, 0)
            ready = matched and consumed_qty > 0 and available >= consumed_qty
            if ready:
                pipe_stock[resource] = available - consumed_qty
        elif '管件法兰' in material_type:
            code = str(detail.get(pre_matcher.MATERIAL_CODE_COL, '') or '').strip()
            quantity = _number_value(detail.get('匹配数量'))
            current_stock = fitting_stock.get(code, 0)
            ready = (
                matched
                and quantity > 0
                and current_stock >= quantity
            )
            if ready:
                fitting_stock[code] = current_stock - quantity
        readiness[seq] = readiness.get(seq, True) and ready
    return {seq for seq, ready in readiness.items() if ready}

def _weld_requires_anti_corrosion(row):
    pipe_demands, fitting_demands = pre_matcher._build_weld_material_demands(row)
    demands = list(pipe_demands or []) + list(fitting_demands or [])
    return any(demand.get(pre_matcher.INVENTORY_POOL_KEY) == pre_matcher.ANTI_CORROSION_POOL for demand in demands)

def _matched_detail_rows_for_library_seqs(detail_df, library_seqs):
    if detail_df.empty or COLUMNS['library_seq'] not in detail_df.columns:
        return detail_df.iloc[0:0].copy()
    seqs = {str(value or '').strip() for value in library_seqs if str(value or '').strip()}
    if not seqs:
        return detail_df.iloc[0:0].copy()
    matched_mask = detail_df[COLUMNS['library_seq']].fillna('').astype(str).str.strip().isin(seqs)
    if pre_matcher.MATCH_RESULT_COL in detail_df.columns:
        matched_mask &= detail_df[pre_matcher.MATCH_RESULT_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)
    return detail_df.loc[matched_mask].copy()

def _parse_pipe_consumption_from_reason(reason_text, demand_qty):
    match = re.search(r'占用\s*([0-9]+(?:\.[0-9]+)?)\s*米', str(reason_text or ''))
    if match:
        try:
            return float(match.group(1))
        except ValueError:
            pass
    return float(demand_qty)

def _remove_pipe_allocations_from_row(row, allocations, precision=3):
    cut_list = pre_matcher.cutting_main._parse_cut_lengths(row.get(pre_matcher.CUT_LENGTHS_COL, '[]'))
    loss_list = pre_matcher.cutting_main._parse_cut_lengths(row.get(pre_matcher.CUT_LOSSES_COL, '[]'))
    consumed_list = pre_matcher.cutting_main._parse_cut_lengths(row.get(pre_matcher.CONSUMED_LENGTHS_COL, '[]'))
    if not consumed_list:
        return row, 0.0, 0

    restored_consumed = 0.0
    released_count = 0
    for demand_qty, consumed_qty in allocations:
        if not consumed_list:
            break
        demand_qty = round(float(demand_qty), precision)
        consumed_qty = round(float(consumed_qty), precision)
        remove_index = None
        for index, consumed in enumerate(consumed_list):
            cut_value = cut_list[index] if index < len(cut_list) else consumed
            if round(float(cut_value), precision) == demand_qty and round(float(consumed), precision) == consumed_qty:
                remove_index = index
                break
        if remove_index is None:
            for index, cut_value in enumerate(cut_list):
                if round(float(cut_value), precision) == demand_qty:
                    remove_index = index
                    break
        if remove_index is None:
            remove_index = len(consumed_list) - 1

        restored_consumed += float(consumed_list.pop(remove_index))
        if remove_index < len(cut_list):
            cut_list.pop(remove_index)
        if remove_index < len(loss_list):
            loss_list.pop(remove_index)
        released_count += 1

    current_remaining = pd.to_numeric(row.get(pre_matcher.REMAINING_LENGTH_COL), errors='coerce')
    row[pre_matcher.CUT_LENGTHS_COL] = pre_matcher.cutting_main._format_cut_lengths(cut_list)
    row[pre_matcher.CUT_LOSSES_COL] = pre_matcher.cutting_main._format_cut_lengths(loss_list)
    row[pre_matcher.CONSUMED_LENGTHS_COL] = pre_matcher.cutting_main._format_cut_lengths(consumed_list)
    row[pre_matcher.REMAINING_LENGTH_COL] = round(
        (float(current_remaining) if pd.notna(current_remaining) else 0.0) + restored_consumed,
        precision,
    )
    return row, restored_consumed, released_count

def _restore_locked_materials_from_details(pipe_df, fitting_df, detail_df):
    updated_pipe_df = pre_matcher._normalize_pipe_library_or_empty(pipe_df)
    updated_fitting_df = pre_matcher._normalize_fitting_library_or_empty(fitting_df)
    pipe_release_count = 0
    fitting_release_count = 0

    pipe_indexes_by_resource = {}
    if pre_matcher.PIPE_UNIQUE_CODE_COL in updated_pipe_df.columns:
        for index, value in updated_pipe_df[pre_matcher.PIPE_UNIQUE_CODE_COL].items():
            resource = str(value or '').strip()
            if resource:
                pipe_indexes_by_resource.setdefault(resource, index)

    fitting_indexes_by_code = {}
    if pre_matcher.MATERIAL_CODE_COL in updated_fitting_df.columns:
        for index, value in updated_fitting_df[pre_matcher.MATERIAL_CODE_COL].items():
            material_code = str(value or '').strip()
            if material_code:
                fitting_indexes_by_code.setdefault(material_code, index)

    pipe_allocations = {}
    fitting_quantities = {}
    fitting_counts = {}
    for detail in detail_df.to_dict('records'):
        material_type = str(detail.get(pre_matcher.MATCH_TYPE_COL, '') or '')
        material_code = str(detail.get(pre_matcher.MATERIAL_CODE_COL, '') or '').strip()
        resource = str(detail.get(pre_matcher.MATCHED_RESOURCE_COL, '') or '').strip()
        matched_qty = pd.to_numeric(detail.get('匹配数量'), errors='coerce')
        demand_qty = pd.to_numeric(detail.get('需求数量'), errors='coerce')
        if pd.isna(matched_qty) or float(matched_qty) <= 0:
            continue

        if '管子' in material_type:
            demand = float(demand_qty) if pd.notna(demand_qty) else float(matched_qty)
            consumed = _parse_pipe_consumption_from_reason(detail.get(pre_matcher.MATCH_REASON_COL, ''), demand)
            pipe_allocations.setdefault(resource, []).append((demand, consumed))
            continue

        if '管件法兰' in material_type:
            fitting_quantities[material_code] = fitting_quantities.get(material_code, 0.0) + float(matched_qty)
            fitting_counts[material_code] = fitting_counts.get(material_code, 0) + 1

    for resource, allocations in pipe_allocations.items():
        row_index = pipe_indexes_by_resource.get(resource)
        if row_index is None:
            continue
        row, restored, released_count = _remove_pipe_allocations_from_row(
            updated_pipe_df.loc[row_index].copy(),
            allocations,
        )
        updated_pipe_df.loc[row_index, row.index] = row
        if restored > 0:
            pipe_release_count += released_count

    for material_code, restored_quantity in fitting_quantities.items():
        row_index = fitting_indexes_by_code.get(material_code)
        if row_index is None:
            continue
        current_qty = pd.to_numeric(updated_fitting_df.at[row_index, pre_matcher.FITTING_STOCK_QTY_COL], errors='coerce')
        updated_fitting_df.at[row_index, pre_matcher.FITTING_STOCK_QTY_COL] = (
            float(current_qty) if pd.notna(current_qty) else 0.0
        ) + restored_quantity
        fitting_release_count += fitting_counts[material_code]

    return updated_pipe_df, updated_fitting_df, pipe_release_count, fitting_release_count

def _decrease_released_locked_quantities(
    pipe_df, fitting_df, detail_df, completed_resources=None, track_corrosion=False
):
    pipe_out = pipe_df.copy()
    fitting_out = fitting_df.copy()
    completed_pipe_resources, completed_fitting_codes = completed_resources or (set(), set())
    for detail in detail_df.fillna('').to_dict('records'):
        matched_qty = _number_value(detail.get('匹配数量'))
        if matched_qty <= 0:
            continue
        material_type = str(detail.get(pre_matcher.MATCH_TYPE_COL, ''))
        if '管子' in material_type:
            resource = str(detail.get(pre_matcher.MATCHED_RESOURCE_COL, '')).strip()
            mask = pipe_out[pre_matcher.PIPE_UNIQUE_CODE_COL].fillna('').astype(str).str.strip().eq(resource)
            if mask.any():
                index = pipe_out.index[mask][0]
                consumed = _parse_pipe_consumption_from_reason(
                    detail.get(pre_matcher.MATCH_REASON_COL, ''), matched_qty
                )
                if track_corrosion:
                    coated = min(_number_value(pipe_out.at[index, COATED_LOCKED_QTY_COL]), consumed)
                    if coated <= 0 and resource in completed_pipe_resources:
                        coated = consumed
                    uncoated = max(consumed - coated, 0)
                    pipe_out.at[index, COATED_LOCKED_QTY_COL] = f'{round(max(_number_value(pipe_out.at[index, COATED_LOCKED_QTY_COL]) - coated, 0), 3):g}'
                    pipe_out.at[index, UNCOATED_LOCKED_QTY_COL] = f'{round(max(_number_value(pipe_out.at[index, UNCOATED_LOCKED_QTY_COL]) - uncoated, 0), 3):g}'
                    if coated > 0:
                        _add_inventory_value(pipe_out, index, ANTI_CORROSION_STOCK_QTY_COL, coated)
                elif LOCKED_QTY_COL in pipe_out.columns:
                    pipe_out.at[index, LOCKED_QTY_COL] = f'{round(max(_number_value(pipe_out.at[index, LOCKED_QTY_COL]) - consumed, 0), 3):g}'
            continue
        if '管件法兰' in material_type:
            code = str(detail.get(pre_matcher.MATERIAL_CODE_COL, '')).strip()
            mask = fitting_out[pre_matcher.MATERIAL_CODE_COL].fillna('').astype(str).str.strip().eq(code)
            if mask.any():
                index = fitting_out.index[mask][0]
                if track_corrosion:
                    coated = min(_number_value(fitting_out.at[index, COATED_LOCKED_QTY_COL]), matched_qty)
                    if coated <= 0 and code in completed_fitting_codes:
                        coated = matched_qty
                    uncoated = max(matched_qty - coated, 0)
                    fitting_out.at[index, COATED_LOCKED_QTY_COL] = f'{round(max(_number_value(fitting_out.at[index, COATED_LOCKED_QTY_COL]) - coated, 0), 3):g}'
                    fitting_out.at[index, UNCOATED_LOCKED_QTY_COL] = f'{round(max(_number_value(fitting_out.at[index, UNCOATED_LOCKED_QTY_COL]) - uncoated, 0), 3):g}'
                    if coated > 0:
                        _add_inventory_value(fitting_out, index, ANTI_CORROSION_STOCK_QTY_COL, coated)
                elif LOCKED_QTY_COL in fitting_out.columns:
                    fitting_out.at[index, LOCKED_QTY_COL] = f'{round(max(_number_value(fitting_out.at[index, LOCKED_QTY_COL]) - matched_qty, 0), 3):g}'
    return pipe_out, fitting_out

def _restore_material_inventory_pools(
    pipe_df, fitting_df, anti_pipe_df, anti_fitting_df, detail_df, project=None
):
    material_types = detail_df.get(pre_matcher.MATCH_TYPE_COL, pd.Series('', index=detail_df.index))
    anti_mask = material_types.fillna('').astype(str).str.strip().str.startswith(pre_matcher.ANTI_CORROSION_POOL)
    ordinary_details = detail_df.loc[~anti_mask].copy()
    anti_details = detail_df.loc[anti_mask].copy()
    pipe_out, fitting_out, ordinary_pipe_count, ordinary_fitting_count = _restore_locked_materials_from_details(
        pipe_df, fitting_df, ordinary_details
    )
    anti_pipe_out, anti_fitting_out, anti_pipe_count, anti_fitting_count = _restore_locked_materials_from_details(
        anti_pipe_df, anti_fitting_df, anti_details
    )
    pipe_out, fitting_out = _decrease_released_locked_quantities(pipe_out, fitting_out, ordinary_details)
    anti_pipe_out, anti_fitting_out = _decrease_released_locked_quantities(
        anti_pipe_out,
        anti_fitting_out,
        anti_details,
        _completed_anti_corrosion_resources(project) if project is not None else None,
        track_corrosion=True,
    )
    return (
        pipe_out,
        fitting_out,
        anti_pipe_out,
        anti_fitting_out,
        ordinary_pipe_count + anti_pipe_count,
        ordinary_fitting_count + anti_fitting_count,
    )

def _locked_material_library_seqs(result_df):
    if result_df is None or result_df.empty or COLUMNS['library_seq'] not in result_df.columns:
        return set()
    mask = pd.Series(True, index=result_df.index)
    if STATUS_COL in result_df.columns:
        mask &= result_df[STATUS_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)
    return {
        str(value or '').strip()
        for value in result_df.loc[mask, COLUMNS['library_seq']]
        if str(value or '').strip()
    }

def _cutting_started_library_seqs(weld_df):
    if weld_df is None or weld_df.empty or COLUMNS['library_seq'] not in weld_df.columns:
        return set()
    cutting_col = COLUMNS['material_cutting_status']
    if cutting_col not in weld_df.columns:
        return set()
    cutting_mask = pre_matcher._to_bool_series(weld_df[cutting_col])
    return {
        str(value or '').strip()
        for value in weld_df.loc[cutting_mask, COLUMNS['library_seq']]
        if str(value or '').strip()
    }

def _release_reusable_material_locks_before_matching(
    project, weld_df, pipe_df, fitting_df, anti_pipe_df, anti_fitting_df
):
    result_df, _, _ = _source_dataframe(
        project,
        'pre-schedule',
        'material-locking',
        WeldPreScheduleRow,
        sheet_name='预排产匹配结果',
    )
    detail_df, _, _ = _source_dataframe(
        project,
        'pre-schedule',
        'material-locking',
        MaterialMatchDetailRow,
        sheet_name='材料匹配明细',
    )
    locked_seqs = _locked_material_library_seqs(result_df)
    if not locked_seqs:
        return pipe_df, fitting_df, anti_pipe_df, anti_fitting_df, set(), 0, 0, 0

    cutting_started_seqs = _cutting_started_library_seqs(weld_df)
    releasable_seqs = locked_seqs - cutting_started_seqs
    if not releasable_seqs:
        return (
            pipe_df, fitting_df, anti_pipe_df, anti_fitting_df,
            set(), 0, 0, len(locked_seqs & cutting_started_seqs),
        )

    release_details = _matched_detail_rows_for_library_seqs(detail_df, releasable_seqs)
    (
        updated_pipe_df, updated_fitting_df, updated_anti_pipe_df, updated_anti_fitting_df,
        pipe_release_count, fitting_release_count,
    ) = _restore_material_inventory_pools(
        pipe_df, fitting_df, anti_pipe_df, anti_fitting_df, release_details, project=project
    )
    return (
        updated_pipe_df,
        updated_fitting_df,
        updated_anti_pipe_df,
        updated_anti_fitting_df,
        releasable_seqs,
        pipe_release_count,
        fitting_release_count,
        len(locked_seqs & cutting_started_seqs),
    )

def release_material_locks_from_database(project, selected_library_seqs):
    selected_values = {
        str(value or '').strip()
        for value in (selected_library_seqs or [])
        if str(value or '').strip()
    }
    if not selected_values:
        raise ValueError('请至少选择一条材料匹配锁定结果')

    ensure_project_tables(project)
    with using_project_tables(project):
        result_df, source, _ = _source_dataframe(
            project,
            'pre-schedule',
            'material-locking',
            WeldPreScheduleRow,
            sheet_name='预排产匹配结果',
        )
        detail_df, _, _ = _source_dataframe(
            project,
            'pre-schedule',
            'material-locking',
            MaterialMatchDetailRow,
            sheet_name='材料匹配明细',
        )
        if source is None or result_df.empty:
            raise ValueError('数据库中没有材料匹配锁定结果，无法释放材料')
        seq_col = COLUMNS['library_seq']
        if seq_col not in result_df.columns:
            raise ValueError('材料匹配锁定结果缺少库序号，无法释放材料')

        weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
        pipe_df, _, _ = _source_dataframe(project, 'library', 'pipe-library', PipeMaterialRow)
        fitting_df, _, _ = _source_dataframe(project, 'library', 'fitting-library', FittingMaterialRow)
        anti_pipe_df, _, _ = _source_dataframe(project, 'library', 'anti-pipe-library', PipeMaterialRow)
        anti_fitting_df, _, _ = _source_dataframe(project, 'library', 'anti-fitting-library', FittingMaterialRow)
        if weld_df.empty:
            weld_df = _model_dataframe(WeldLibraryRow, project, source_file__source_key='weld-library')
        if pipe_df.empty:
            pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='pipe-library')
        if fitting_df.empty:
            fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='fitting-library')
        if anti_pipe_df.empty:
            anti_pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='anti-pipe-library')
        if anti_fitting_df.empty:
            anti_fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='anti-fitting-library')

        cutting_started_seqs = _cutting_started_library_seqs(weld_df)
        releasable_seqs = selected_values - cutting_started_seqs
        if not releasable_seqs:
            return {
                'selected_count': len(selected_values),
                'released_count': 0,
                'skipped_completed_count': len(selected_values & cutting_started_seqs),
                'pipe_release_count': 0,
                'fitting_release_count': 0,
            }

        release_details = _matched_detail_rows_for_library_seqs(detail_df, releasable_seqs)
        (
            updated_pipe_df,
            updated_fitting_df,
            updated_anti_pipe_df,
            updated_anti_fitting_df,
            pipe_release_count,
            fitting_release_count,
        ) = _restore_material_inventory_pools(
            pipe_df,
            fitting_df,
            anti_pipe_df,
            anti_fitting_df,
            release_details,
            project=project,
        )
        _sync_library_dataframe(project, 'pipe-library', '管子材料库', updated_pipe_df)
        _sync_library_dataframe(project, 'fitting-library', '管件法兰材料库', updated_fitting_df)
        _sync_library_dataframe(project, 'anti-pipe-library', '防腐管子材料库', updated_anti_pipe_df)
        _sync_library_dataframe(project, 'anti-fitting-library', '防腐管件法兰材料库', updated_anti_fitting_df)

        result_df = result_df.copy()
        release_mask = result_df[seq_col].fillna('').astype(str).str.strip().isin(releasable_seqs)
        locked_release_mask = release_mask
        if STATUS_COL in result_df.columns:
            locked_release_mask &= result_df[STATUS_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)
            result_df.loc[locked_release_mask, STATUS_COL] = RELEASED_MATERIAL_STATUS
        if pre_matcher.MATCH_SEQ_COL in result_df.columns:
            result_df.loc[locked_release_mask, pre_matcher.MATCH_SEQ_COL] = ''
        if pre_matcher.REASON_COL in result_df.columns:
            result_df.loc[locked_release_mask, pre_matcher.REASON_COL] = RELEASED_MATERIAL_REASON
        released_count = int(locked_release_mask.sum())

        if not detail_df.empty and seq_col in detail_df.columns:
            keep_mask = ~detail_df[seq_col].fillna('').astype(str).str.strip().isin(releasable_seqs)
            detail_df = detail_df.loc[keep_mask].copy()

        sync_dataframes(
            project,
            'pre-schedule',
            'material-locking',
            '材料匹配锁定结果.xlsx',
            'database://pre-schedule/material-locking/材料匹配锁定结果.xlsx',
            {'预排产匹配结果': result_df, '材料匹配明细': detail_df},
            PRE_SCHEDULE_MODELS,
        )

        _sync_weld_status_values(project, [
            {
                'library_seq': library_seq,
                'material_arrival_status': False,
                'material_anti_corrosion_status': False,
            }
            for library_seq in releasable_seqs
        ])

        return {
            'selected_count': len(selected_values),
            'released_count': released_count,
            'skipped_completed_count': len(selected_values & cutting_started_seqs),
            'pipe_release_count': pipe_release_count,
            'fitting_release_count': fitting_release_count,
        }

def match_and_lock_materials_from_database(
    project,
    only_auto_weld=False,
    concentration_dimension=None,
    concentration_threshold_percent=None,
    selection_mode='auto',
    selected_library_seqs=None,
    preserve_matched_results=False,
):
    ensure_project_tables(project)
    with using_project_tables(project):
        weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
        pipe_df, _, _ = _source_dataframe(project, 'library', 'pipe-library', PipeMaterialRow)
        fitting_df, _, _ = _source_dataframe(project, 'library', 'fitting-library', FittingMaterialRow)
        anti_pipe_df, _, _ = _source_dataframe(project, 'library', 'anti-pipe-library', PipeMaterialRow)
        anti_fitting_df, _, _ = _source_dataframe(project, 'library', 'anti-fitting-library', FittingMaterialRow)
        if weld_df.empty:
            weld_df = _model_dataframe(WeldLibraryRow, project, source_file__source_key='weld-library')
        if pipe_df.empty:
            pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='pipe-library')
        if fitting_df.empty:
            fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='fitting-library')
        if anti_pipe_df.empty:
            anti_pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='anti-pipe-library')
        if anti_fitting_df.empty:
            anti_fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='anti-fitting-library')
        if weld_df.empty:
            raise ValueError('数据库中预制焊口库为空，无法进行材料匹配锁定')
        if pipe_df.empty and fitting_df.empty and anti_pipe_df.empty and anti_fitting_df.empty:
            raise ValueError('数据库中没有可用材料库存，无法进行材料匹配锁定')

        previous_result_df, _, _ = _source_dataframe(
            project,
            'pre-schedule',
            'material-locking',
            WeldPreScheduleRow,
            sheet_name='预排产匹配结果',
        )
        previous_detail_df, _, _ = _source_dataframe(
            project,
            'pre-schedule',
            'material-locking',
            MaterialMatchDetailRow,
            sheet_name='材料匹配明细',
        )
        preserved_seqs = (
            _locked_material_library_seqs(previous_result_df)
            if preserve_matched_results
            else set()
        )
        if preserve_matched_results:
            reusable_released_seqs = set()
            reusable_pipe_release_count = 0
            reusable_fitting_release_count = 0
            skipped_cutting_started_count = 0
        else:
            (
                pipe_df,
                fitting_df,
                anti_pipe_df,
                anti_fitting_df,
                reusable_released_seqs,
                reusable_pipe_release_count,
                reusable_fitting_release_count,
                skipped_cutting_started_count,
            ) = _release_reusable_material_locks_before_matching(
                project, weld_df, pipe_df, fitting_df, anti_pipe_df, anti_fitting_df
            )

        pipe_df = pre_matcher._normalize_pipe_library_or_empty(pipe_df)
        fitting_df = pre_matcher._normalize_fitting_library_or_empty(fitting_df)
        anti_pipe_df = pre_matcher._normalize_pipe_library_or_empty(anti_pipe_df)
        anti_fitting_df = pre_matcher._normalize_fitting_library_or_empty(anti_fitting_df)
        pipe_states_by_pool = {
            pre_matcher.ORDINARY_POOL: pre_matcher._build_pipe_states(pipe_df),
            pre_matcher.ANTI_CORROSION_POOL: pre_matcher._build_pipe_states(anti_pipe_df),
        }
        fitting_stock_by_pool = {
            pre_matcher.ORDINARY_POOL: pre_matcher._build_fitting_stock(fitting_df),
            pre_matcher.ANTI_CORROSION_POOL: pre_matcher._build_fitting_stock(anti_fitting_df),
        }

        selection_mode = str(selection_mode or 'auto').strip().lower()
        if selection_mode not in {'auto', 'manual'}:
            raise ValueError('材料匹配选择方式无效')
        selected_values = {
            str(value or '').strip()
            for value in (selected_library_seqs or [])
            if str(value or '').strip()
        }

        candidate_df = pre_matcher._prepare_uncompleted_welds(weld_df, only_auto_weld=only_auto_weld)
        cutting_col = COLUMNS['material_cutting_status']
        if cutting_col in candidate_df.columns:
            candidate_df = candidate_df.loc[~pre_matcher._to_bool_series(candidate_df[cutting_col])].copy()
        seq_col = COLUMNS['library_seq']
        if preserved_seqs and seq_col in candidate_df.columns:
            candidate_df = candidate_df.loc[
                ~candidate_df[seq_col].fillna('').astype(str).str.strip().isin(preserved_seqs)
            ].copy()
        if selection_mode == 'manual':
            if not selected_values:
                raise ValueError('手动选择模式下请至少选择一条预制焊口记录')
            if seq_col not in candidate_df.columns:
                raise ValueError('预制焊口库缺少库序号，无法按手动选择匹配材料')
            candidate_df = candidate_df.loc[
                candidate_df[seq_col].fillna('').astype(str).str.strip().isin(selected_values)
            ].copy()
            if candidate_df.empty and not preserved_seqs:
                raise ValueError('选中的预制焊口没有可匹配的未完成记录')

        accepted_rows = []
        rejected_rows = []
        all_rows = []
        detail_rows = []
        match_seq = 1
        if preserved_seqs and '预排产序号' in previous_result_df.columns:
            previous_match_seqs = pd.to_numeric(
                previous_result_df['预排产序号'],
                errors='coerce',
            ).dropna()
            if not previous_match_seqs.empty:
                match_seq = int(previous_match_seqs.max()) + 1
        group_cols = [pre_matcher.COLUMNS['unit'], pre_matcher.COLUMNS['pipeline']]
        for _, group_df in candidate_df.groupby(group_cols, sort=False, dropna=False):
            group_result = pre_matcher._simulate_group_matches_by_inventory(
                group_df,
                pipe_states_by_pool,
                fitting_stock_by_pool,
                match_seq,
            )
            detail_rows.extend(group_result['detail_rows'])
            if pre_matcher._group_should_be_rejected(group_result):
                group_rejected_rows, group_all_rows = pre_matcher._reject_group_rows(group_result)
                rejected_rows.extend(group_rejected_rows)
                all_rows.extend(group_all_rows)
                continue
            if not pre_matcher._meets_pipeline_concentration(
                group_result['all_rows'],
                concentration_dimension,
                concentration_threshold_percent,
            ):
                group_rejected_rows, group_all_rows = pre_matcher._reject_pipeline_rows(group_result['all_rows'])
                rejected_rows.extend(group_rejected_rows)
                all_rows.extend(group_all_rows)
                continue

            accepted_rows.extend(group_result['accepted_rows'])
            rejected_rows.extend(group_result['rejected_rows'])
            all_rows.extend(group_result['all_rows'])
            for pool, updates in group_result['pipe_state_updates_by_pool'].items():
                pipe_states_by_pool[pool].update(updates)
            for pool, updates in group_result['fitting_stock_updates_by_pool'].items():
                fitting_stock_by_pool[pool].update(updates)
            match_seq = group_result['next_seq']

        result_df = pd.DataFrame(all_rows)
        no_anti_corrosion_seqs = {
            str(row.get(seq_col, '')).strip()
            for row in accepted_rows
            if str(row.get(seq_col, '')).strip() and not _weld_requires_anti_corrosion(row)
        }
        if not result_df.empty:
            result_df['防腐委托单号'] = result_df.get('防腐委托单号', '')
            result_df['防腐日期'] = result_df.get('防腐日期', '')
            no_anti_mask = result_df[seq_col].fillna('').astype(str).str.strip().isin(no_anti_corrosion_seqs)
            result_df.loc[no_anti_mask, ['防腐委托单号', '防腐日期']] = '/'
        detail_df = pd.DataFrame(detail_rows, columns=pre_matcher.PRE_SCHEDULE_DETAIL_COLUMNS)
        if preserved_seqs:
            preserved_result_df = previous_result_df.loc[
                previous_result_df[seq_col].fillna('').astype(str).str.strip().isin(preserved_seqs)
            ].copy()
            preserved_detail_df = _matched_detail_rows_for_library_seqs(
                previous_detail_df,
                preserved_seqs,
            )
            result_df = pd.concat([preserved_result_df, result_df], ignore_index=True, sort=False)
            detail_df = pd.concat([preserved_detail_df, detail_df], ignore_index=True, sort=False)
        corroded_anti_seqs = _corroded_anti_material_library_seqs(
            detail_df, anti_pipe_df, anti_fitting_df
        )
        updated_pipe_df = pre_matcher._apply_pipe_states_to_df(
            pipe_df, pipe_states_by_pool[pre_matcher.ORDINARY_POOL]
        )
        updated_fitting_df = pre_matcher._apply_fitting_stock_to_df(
            fitting_df, fitting_stock_by_pool[pre_matcher.ORDINARY_POOL]
        )
        updated_anti_pipe_df = pre_matcher._apply_pipe_states_to_df(
            anti_pipe_df, pipe_states_by_pool[pre_matcher.ANTI_CORROSION_POOL]
        )
        updated_anti_fitting_df = pre_matcher._apply_fitting_stock_to_df(
            anti_fitting_df, fitting_stock_by_pool[pre_matcher.ANTI_CORROSION_POOL]
        )
        updated_pipe_df = _apply_locked_quantity_deltas(pipe_df, updated_pipe_df, is_pipe=True)
        updated_fitting_df = _apply_locked_quantity_deltas(fitting_df, updated_fitting_df, is_pipe=False)
        updated_anti_pipe_df = _apply_locked_quantity_deltas(
            anti_pipe_df, updated_anti_pipe_df, is_pipe=True, track_corrosion=True
        )
        updated_anti_fitting_df = _apply_locked_quantity_deltas(
            anti_fitting_df, updated_anti_fitting_df, is_pipe=False, track_corrosion=True
        )

        weld_df = _ensure_weld_material_status_columns(weld_df)
        accepted_seqs = {
            str(row.get(seq_col, '')).strip()
            for row in accepted_rows
            if str(row.get(seq_col, '')).strip()
        }
        arrival_col = COLUMNS['material_arrival_status']
        anti_col = COLUMNS['material_anti_corrosion_status']
        arrived_count = 0
        pending_count = 0
        status_rows = [
            {
                'library_seq': library_seq,
                'material_arrival_status': False,
                'material_anti_corrosion_status': False,
            }
            for library_seq in reusable_released_seqs
        ]
        for _, row in weld_df.iterrows():
            library_seq = str(row.get(seq_col, '')).strip()
            if library_seq in preserved_seqs:
                continue
            if selection_mode == 'manual' and library_seq not in selected_values:
                continue
            if library_seq and library_seq in accepted_seqs:
                anti_status = not _weld_requires_anti_corrosion(row) or library_seq in corroded_anti_seqs
                status_rows.append({
                    'library_seq': library_seq,
                    'material_arrival_status': True,
                    'material_anti_corrosion_status': anti_status,
                })
                arrived_count += 1
            else:
                if library_seq:
                    status_rows.append({
                        'library_seq': library_seq,
                        'material_arrival_status': False,
                        'material_anti_corrosion_status': False,
                    })
                pending_count += 1
        with transaction.atomic():
            sync_dataframes(
                project,
                'pre-schedule',
                'material-locking',
                '材料匹配锁定结果.xlsx',
                'database://pre-schedule/material-locking/材料匹配锁定结果.xlsx',
                {'预排产匹配结果': result_df, '材料匹配明细': detail_df},
                PRE_SCHEDULE_MODELS,
                differential=True,
                update_common_data=False,
                sync_status=False,
            )
            _sync_library_dataframe(
                project,
                'pipe-library',
                '管子材料库.xlsx',
                updated_pipe_df,
                differential=True,
            )
            _sync_library_dataframe(
                project,
                'fitting-library',
                '管件法兰材料库.xlsx',
                updated_fitting_df,
                differential=True,
            )
            _sync_library_dataframe(
                project, 'anti-pipe-library', '防腐管子材料库', updated_anti_pipe_df, differential=True
            )
            _sync_library_dataframe(
                project, 'anti-fitting-library', '防腐管件法兰材料库', updated_anti_fitting_df, differential=True
            )
            _sync_weld_status_values(project, status_rows)
            _set_no_anti_corrosion_placeholders(project, no_anti_corrosion_seqs)

        return {
            'candidate_count': len(candidate_df),
            'locked_count': len(accepted_rows),
            'rejected_count': len(rejected_rows),
            'detail_count': len(detail_df),
            'arrived_count': arrived_count,
            'pending_count': pending_count,
            'pipe_count': len(updated_pipe_df),
            'fitting_count': len(updated_fitting_df),
            'released_previous_lock_count': len(reusable_released_seqs),
            'released_previous_pipe_count': reusable_pipe_release_count,
            'released_previous_fitting_count': reusable_fitting_release_count,
            'skipped_cutting_started_lock_count': skipped_cutting_started_count,
            'preserved_matched_count': len(preserved_seqs),
        }
