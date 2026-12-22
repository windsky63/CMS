"""Original scheduling rules with persistence branches removed; see PLAN_SOURCE.json."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from itertools import chain
import pandas as pd
from .algorithms import schedule as future_schedule
from .algorithms.cutting import weld_pre_schedule_matcher as pre_matcher
from .algorithms.cutting.cutting_config import MATCHED_STATUS, STATUS_COL
from .algorithms.welding.weld_config import COLUMNS, EXTRACT
from .algorithms.welding.auto_weld_schedule.extract_welds import extract_welds_multiple_times, sort_and_clean_data
from .algorithms.anti_corrosion.main import build_anti_corrosion_commission_from_pre_schedule
from .algorithms.anti_corrosion import pre_schedule_matcher as anti_pre_matcher
from .algorithms.arrival.material_library_maintenance import add_anti_corrosion_area
from .preschedule_algorithms import match_anti_corrosion_pre_schedule_from_database
from .preschedule_jobs import project_process_sequence
from .services import role_spec
from .form_frames import _source_dataframe, _model_dataframe, ensure_project_tables, using_project_tables
from .plan_inputs import (_master_welding_date_values, _completed_weld_keys_from_database,
    _cutting_schedule_source_from_master, _filter_pre_schedule_for_master_weld_date,
    _anti_corrosion_match_detail_dataframe, _enrich_extractions_with_anti_corrosion_references)
MasterScheduleRow = 'MasterScheduleRow'
WeldCommonData = 'WeldCommonData'
WeldLibraryRow = 'WeldLibraryRow'
WeldPreScheduleRow = 'WeldPreScheduleRow'
PipeMaterialRow = 'PipeMaterialRow'
FittingMaterialRow = 'FittingMaterialRow'
MASTER_BOOLEAN_STATUS_FIELDS = {'material_arrival_status', 'material_anti_corrosion_status', 'material_cutting_status', 'completed_flag'}
def model_field_labels(role):
    return {field['key']: field['label'] for field in role_spec(role)['fields']}
def coerce_boolean(value):
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {'1', 'true', 't', 'yes', 'y', '是', '已完成', '完成'}:
        return True
    if text in {'0', 'false', 'f', 'no', 'n', '否', '未完成', '未', ''}:
        return False
    return bool(text)


WELDING_PRIMARY_PLAN_FILE_NAME = '管段焊口表.xlsx'

CUTTING_PRIMARY_PLAN_FILE_NAME = '下料排产单.xlsx'

ANTI_CORROSION_MATERIAL_ORDER_FILE_NAME = '防腐材料单.xlsx'

ANTI_CORROSION_WELD_ORDER_FILE_NAME = '防腐焊口单.xlsx'

ANTI_CORROSION_MATERIAL_ORDER_SHEET_NAME = '防腐材料单'

ANTI_CORROSION_WELD_ORDER_SHEET_NAME = '防腐焊口单'

CUTTING_HIDDEN_DATA_COLUMNS = {'计划文件夹', '计划日期', future_schedule.WELD_ORDER_NO_COL, future_schedule.WELD_DATE_COL}

DEFAULT_MASTER_ANTI_CORROSION_AREA = 1500

DEFAULT_MASTER_CUTTING_WELDING_DIAMETER = 260

MASTER_COMMON_STAGE_COLUMNS = {'库序号', '来源工作表', '单元号', '管线号', '管段号', '初始焊口号', '最终焊口号', '寸径', '壁厚', '材质', '优先级', '材料到货状态', '材料防腐状态', '材料下料状态', '材料焊接状态', '是否完成', COLUMNS['unit'], COLUMNS['pipeline'], COLUMNS['segment_no'], COLUMNS['weld_no_start'], COLUMNS['weld_no_final'], COLUMNS['diameter'], COLUMNS['thickness'], COLUMNS['material'], COLUMNS['completed_flag'], COLUMNS['material_arrival_status'], COLUMNS['material_anti_corrosion_status'], COLUMNS['material_cutting_status']} | set(model_field_labels(MasterScheduleRow).values()) | set(model_field_labels(WeldCommonData).values())

ANTI_CORROSION_STAGE_COLUMNS = {'防腐面积', '材料油漆', '材料油漆1', '材料油漆2'}

PLAN_STAGE_EXCLUDED_COLUMNS = {'计划文件夹', '计划日期'}

def _text_value(value):
    text = str(value or '').strip()
    return '' if text.lower() == 'nan' else text

def _row_first(row, *columns):
    for column in columns:
        if column in row:
            value = _text_value(row.get(column, ''))
            if value:
                return value
    return ''

def _row_boolean(row, *columns):
    for column in columns:
        if column not in row:
            continue
        value = row.get(column)
        if value in (None, ''):
            continue
        return coerce_boolean(value)
    return None

def _date_value(value):
    return _text_value(value).replace('-', '')[:8]

def _stage_payload_for_row(row, plan_key):
    if plan_key == 'anti-corrosion':
        allowed = ANTI_CORROSION_STAGE_COLUMNS
    else:
        allowed = None
    excluded = PLAN_STAGE_EXCLUDED_COLUMNS
    payload = {}
    for key, value in row.items():
        text_key = str(key)
        if text_key.startswith('_') or text_key in MASTER_COMMON_STAGE_COLUMNS or text_key in excluded:
            continue
        if allowed is not None and text_key not in allowed:
            continue
        payload[text_key] = _text_value(value)
    return {plan_key: payload}

def _master_defaults_from_row(row, plan_key, plan_date):
    defaults = {'source_sheet': _row_first(row, future_schedule.SOURCE_SHEET_COL, '_source_sheet_name'), 'priority': _row_first(row, '优先级'), 'material_arrival_status': _row_boolean(row, COLUMNS['material_arrival_status'], '材料到货状态', '到货状态'), 'material_anti_corrosion_status': _row_boolean(row, COLUMNS['material_anti_corrosion_status'], '材料防腐状态', '防腐状态'), 'material_cutting_status': _row_boolean(row, COLUMNS['material_cutting_status'], '材料下料状态', '下料状态'), 'unit': _row_first(row, COLUMNS['unit']), 'pipeline': _row_first(row, COLUMNS['pipeline']), 'segment_no': _row_first(row, COLUMNS['segment_no']), 'weld_no_start': _row_first(row, COLUMNS['weld_no_start']), 'weld_no_final': _row_first(row, COLUMNS['weld_no_final']), 'diameter': _row_first(row, COLUMNS['diameter']), 'wall_thickness': _row_first(row, COLUMNS['thickness']), 'material': _row_first(row, COLUMNS['material']), 'completed_flag': _row_boolean(row, COLUMNS['completed_flag'], '是否完成')}
    if plan_key == 'anti-corrosion':
        defaults.update({'anti_corrosion_order_no': _row_first(row, '防腐委托单号'), 'anti_corrosion_date': _date_value(_row_first(row, '委托日期') or plan_date)})
    if plan_key == 'cutting':
        defaults.update({'cut_order_no': _row_first(row, future_schedule.CUT_ORDER_NO_COL), 'cut_date': _date_value(_row_first(row, future_schedule.CUT_DATE_COL) or plan_date)})
    if plan_key == 'welding':
        defaults.update({'cut_order_no': _row_first(row, future_schedule.CUT_ORDER_NO_COL), 'cut_date': _date_value(_row_first(row, future_schedule.CUT_DATE_COL)), 'weld_order_no': _row_first(row, future_schedule.WELD_ORDER_NO_COL), 'weld_date': _date_value(_row_first(row, future_schedule.WELD_DATE_COL) or plan_date)})
    stage_payload = _stage_payload_for_row(row, plan_key)
    defaults['stage_payload'] = stage_payload
    return defaults

def _merge_master_defaults(existing, defaults):
    merged = {}
    for key, value in defaults.items():
        if key == 'stage_payload':
            payload = dict(existing.stage_payload or {})
            payload.update(value or {})
            merged[key] = payload
            continue
        current = getattr(existing, key, '')
        merged[key] = value if value not in (None, '') else current
    return merged

def _clean_text_key(value):
    text = str(value or '').strip()
    return '' if text.lower() == 'nan' else text

def _clean_joined(values):
    cleaned = []
    for value in values or []:
        text = _clean_text_key(value)
        if text and text not in cleaned:
            cleaned.append(text)
    return '、'.join(cleaned)

def _first_positive_number(row, columns, fallback=0.0):
    for column in columns:
        value = _numeric_value(row.get(column), 0)
        if value > 0:
            return value
    return _numeric_value(fallback, 0)

def _rows_by_key(dataframe, column):
    if dataframe is None or dataframe.empty or column not in dataframe.columns:
        return {}
    rows = {}
    for _, row in dataframe.iterrows():
        key = _clean_text_key(row.get(column, ''))
        if key and key not in rows:
            rows[key] = row.to_dict()
    return rows

def _material_order_key_text(key):
    return '\x1f'.join((_clean_text_key(part) for part in key))

def _numeric_value(value, default=0.0):
    try:
        if value is None or value == '':
            raise InvalidOperation
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        number = Decimal(str(default or 0))
    return number

def _add_numeric_field(row, column, value):
    row[column] = _numeric_value(row.get(column), 0.0) + _numeric_value(value, 0.0)

def _format_decimal_value(value, decimal_places=4):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return ''
    quant = Decimal('1').scaleb(-decimal_places)
    number = number.quantize(quant, rounding=ROUND_HALF_UP)
    text = format(number, 'f')
    return text.rstrip('0').rstrip('.') if '.' in text else text

def _normalize_material_order_numbers(dataframe):
    if dataframe is None or dataframe.empty:
        return dataframe
    out = dataframe.copy()
    for column in ['委托数量', '焊口需求数量', '匹配数量', '委托面积', '已完成面积']:
        if column in out.columns:
            out[column] = out[column].map(lambda value: _format_decimal_value(value, 4))
    if '单位面积' in out.columns:
        out['单位面积'] = out['单位面积'].map(lambda value: _format_decimal_value(value, 6))
    if '防腐面积' in out.columns:
        out['防腐面积'] = out['防腐面积'].map(lambda value: _format_decimal_value(value, 4))
    return out

def _merge_material_order_detail_quantities(row, detail, include_commission_qty=False):
    demand_qty = _numeric_value(detail.get('需求数量'), 0)
    matched_qty = _numeric_value(detail.get('匹配数量'), 0)
    if demand_qty:
        _add_numeric_field(row, '焊口需求数量', demand_qty)
    if matched_qty:
        _add_numeric_field(row, '匹配数量', matched_qty)
        if include_commission_qty:
            _add_numeric_field(row, '委托数量', matched_qty)

def _demand_identity(demands):
    identity = {'codes': set(), 'uniques': set(), 'pairs': set()}
    for demand in demands:
        material_code = _clean_text_key(demand.get(pre_matcher.MATERIAL_CODE_COL, ''))
        material_unique = _clean_text_key(demand.get(pre_matcher.MATERIAL_UNIQUE_COL, ''))
        if material_code:
            identity['codes'].add(material_code)
        if material_unique:
            identity['uniques'].add(material_unique)
        if material_code or material_unique:
            identity['pairs'].add((material_code, material_unique))
    return identity

def _anti_corrosion_demand_identity(row):
    pipe_demands, fitting_demands = anti_pre_matcher._anti_corrosion_demands(row)
    return (_demand_identity(pipe_demands), _demand_identity(fitting_demands))

def _has_demand_identity(identity):
    return bool(identity.get('codes') or identity.get('uniques'))

def _detail_matches_demand_identity(detail, identity):
    material_code = _clean_text_key(detail.get(pre_matcher.MATERIAL_CODE_COL, ''))
    material_unique = _clean_text_key(detail.get(pre_matcher.MATERIAL_UNIQUE_COL, ''))
    pairs = identity.get('pairs', set())
    if material_unique and ((material_code, material_unique) in pairs or material_unique in identity.get('uniques', set())):
        return True
    return bool(material_code and material_code in identity.get('codes', set()))

def _indexed_detail_rows(detail_df):
    if detail_df is None or detail_df.empty:
        return ({}, {})
    work_df = detail_df.copy()
    if pre_matcher.MATCH_RESULT_COL in work_df.columns:
        work_df = work_df.loc[work_df[pre_matcher.MATCH_RESULT_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)].copy()
    if work_df.empty:
        return ({}, {})
    by_library_seq = {}
    by_pre_schedule_seq = {}
    records = work_df.fillna('').to_dict('records')
    for record in records:
        library_seq = _clean_text_key(record.get('库序号', ''))
        pre_schedule_seq = _clean_text_key(record.get(pre_matcher.MATCH_SEQ_COL, record.get('预排产序号', '')))
        if library_seq:
            by_library_seq.setdefault(library_seq, []).append(record)
        if pre_schedule_seq:
            by_pre_schedule_seq.setdefault(pre_schedule_seq, []).append(record)
    return (by_library_seq, by_pre_schedule_seq)

def _detail_records_for_weld(detail_by_library_seq, detail_by_pre_schedule_seq, row):
    library_seq = _clean_text_key(row.get('库序号', ''))
    pre_schedule_seq = _clean_text_key(row.get(pre_matcher.MATCH_SEQ_COL, row.get('预排产序号', '')))
    records = []
    seen = set()
    for record in detail_by_library_seq.get(library_seq, []):
        marker = id(record)
        if marker in seen:
            continue
        seen.add(marker)
        records.append(record)
    for record in detail_by_pre_schedule_seq.get(pre_schedule_seq, []):
        marker = id(record)
        if marker in seen:
            continue
        seen.add(marker)
        records.append(record)
    return records

def _material_order_row_from_pipe(pipe_row, detail, row, pipe_no):
    out = dict(pipe_row or {})
    material_code = _clean_text_key(out.get(pre_matcher.MATERIAL_CODE_COL, detail.get(pre_matcher.MATERIAL_CODE_COL, '')))
    matched_qty = _numeric_value(detail.get('匹配数量'), 0)
    demand_qty = _numeric_value(detail.get('需求数量'), 0)
    full_qty = _first_positive_number(out, ['原始米数', '库存数量（米）', pre_matcher.REMAINING_LENGTH_COL], fallback=matched_qty or demand_qty)
    out.update({'材料类型': '管子', '材料库类型': '管子材料库', pre_matcher.MATERIAL_CODE_COL: material_code, pre_matcher.MATERIAL_UNIQUE_COL: _clean_text_key(detail.get(pre_matcher.MATERIAL_UNIQUE_COL, '')), '委托数量': full_qty, '焊口需求数量': demand_qty, '匹配数量': matched_qty, pre_matcher.MATCHED_RESOURCE_COL: pipe_no, '已完成面积': Decimal('0')})
    return out

def _material_order_row_from_fitting(fitting_row, detail, row):
    out = dict(fitting_row or {})
    material_code = _clean_text_key(out.get(pre_matcher.MATERIAL_CODE_COL, detail.get(pre_matcher.MATERIAL_CODE_COL, '')))
    matched_qty = _numeric_value(detail.get('匹配数量'), 0)
    demand_qty = _numeric_value(detail.get('需求数量'), 0)
    qty = matched_qty if matched_qty > 0 else demand_qty
    out.update({'材料类型': '管件法兰', '材料库类型': '管件法兰材料库', pre_matcher.MATERIAL_CODE_COL: material_code, pre_matcher.MATERIAL_UNIQUE_COL: _clean_text_key(detail.get(pre_matcher.MATERIAL_UNIQUE_COL, '')), '委托数量': qty, '焊口需求数量': demand_qty, '匹配数量': qty, pre_matcher.MATCHED_RESOURCE_COL: material_code, '已完成面积': Decimal('0')})
    return out

def _finalize_anti_corrosion_material_rows(material_rows):
    if not material_rows:
        return pd.DataFrame()
    normalized_rows = []
    for row in material_rows:
        out = dict(row)
        out['关联库序号'] = _clean_joined(out.pop('_related_library_seqs', []))
        out['关联预排产序号'] = _clean_joined(out.pop('_related_pre_schedule_seqs', []))
        out.pop('_related_weld_rows', None)
        normalized_rows.append(out)
    material_df = pd.DataFrame(normalized_rows)
    material_df = material_df.drop(columns=[pre_matcher.PIPE_UNIQUE_CODE_COL, '管子唯一编号'], errors='ignore')
    material_df = add_anti_corrosion_area(material_df, '委托数量')
    if '防腐面积' in material_df.columns:
        material_df['委托面积'] = material_df['防腐面积']
    if '已完成面积' not in material_df.columns:
        material_df['已完成面积'] = 0.0
    leading_cols = ['防腐委托单号', '委托日期', '材料类型', pre_matcher.MATERIAL_CODE_COL, pre_matcher.MATERIAL_UNIQUE_COL, '委托数量', '焊口需求数量', '匹配数量', '单位面积', '委托面积', '已完成面积', '关联库序号', '关联预排产序号', pre_matcher.MATCHED_RESOURCE_COL, '材料库类型']
    leading_cols = [column for column in leading_cols if column in material_df.columns]
    remaining_cols = [column for column in material_df.columns if column not in leading_cols]
    return _normalize_material_order_numbers(material_df[leading_cols + remaining_cols])

def _split_anti_corrosion_order_by_material_area(material_df, commission_area, options):
    assigned_df = build_anti_corrosion_commission_from_pre_schedule(material_df, commission_area=commission_area, split_by_area=True, date_mode=options.get('dateMode', 'auto'), commission_start_date=options.get('weldStartDate'), manual_commission_dates=options.get('manualWeldDates'), max_days=options.get('maxDays'), skip_holidays=options.get('skipHolidays', False), holiday_dates=options.get('holidayDates'), canceled_weekend_dates=options.get('canceledWeekendDates'))
    if assigned_df.empty:
        return assigned_df
    rename_map = {}
    if '防腐面积' in assigned_df.columns and '委托面积' not in assigned_df.columns:
        rename_map['防腐面积'] = '委托面积'
    assigned_df = assigned_df.rename(columns=rename_map)
    return assigned_df

def _build_anti_corrosion_material_and_weld_orders(pre_df, detail_df, pipe_df, fitting_df, anti_pipe_df, anti_fitting_df, commission_area=1500, preserve_commissions=False, options=None):
    options = options or {}
    if pre_df is None or pre_df.empty:
        return (pd.DataFrame(), pd.DataFrame(), 0)
    detail_by_library_seq, detail_by_pre_schedule_seq = _indexed_detail_rows(detail_df)
    pipe_by_no = {**_rows_by_key(pipe_df, pre_matcher.PIPE_UNIQUE_CODE_COL), **_rows_by_key(anti_pipe_df, pre_matcher.PIPE_UNIQUE_CODE_COL)}
    fitting_by_code = {**_rows_by_key(fitting_df, pre_matcher.MATERIAL_CODE_COL), **_rows_by_key(anti_fitting_df, pre_matcher.MATERIAL_CODE_COL)}
    material_by_key = {}
    material_unique_to_key = {}
    missing_detail_count = 0
    pre_records = pre_df.fillna('').to_dict('records')
    for row in pre_records:
        pipe_identity, fitting_identity = _anti_corrosion_demand_identity(row)
        if not _has_demand_identity(pipe_identity) and (not _has_demand_identity(fitting_identity)):
            continue
        row_details = _detail_records_for_weld(detail_by_library_seq, detail_by_pre_schedule_seq, row)
        if not row_details:
            missing_detail_count += 1
            continue
        library_seq = _clean_text_key(row.get('库序号', ''))
        pre_schedule_seq = _clean_text_key(row.get(pre_matcher.MATCH_SEQ_COL, row.get('预排产序号', '')))
        commission_no = _clean_text_key(row.get('防腐委托单号', '')) if preserve_commissions else ''
        commission_date = _clean_text_key(row.get('委托日期', '')) if preserve_commissions else ''
        for detail in row_details:
            material_type = _clean_text_key(detail.get(pre_matcher.MATCH_TYPE_COL, ''))
            material_code = _clean_text_key(detail.get(pre_matcher.MATERIAL_CODE_COL, ''))
            material_unique = _clean_text_key(detail.get(pre_matcher.MATERIAL_UNIQUE_COL, ''))
            if '管子' in material_type:
                if not _detail_matches_demand_identity(detail, pipe_identity):
                    continue
                pipe_no = _clean_text_key(detail.get(pre_matcher.MATCHED_RESOURCE_COL, ''))
                if not pipe_no:
                    continue
                key = ('pipe', pipe_no, commission_no, commission_date) if preserve_commissions else ('pipe', pipe_no)
                unique_key = ('pipe', material_unique) if material_unique else None
                if unique_key and unique_key in material_unique_to_key and (material_unique_to_key[unique_key] in material_by_key):
                    target = material_by_key[material_unique_to_key[unique_key]]
                else:
                    if key not in material_by_key:
                        material_by_key[key] = _material_order_row_from_pipe(pipe_by_no.get(pipe_no, {}), detail, row, pipe_no)
                        material_by_key[key]['_material_order_key'] = _material_order_key_text(key)
                    else:
                        _merge_material_order_detail_quantities(material_by_key[key], detail, include_commission_qty=False)
                    if unique_key:
                        material_unique_to_key[unique_key] = key
                    target = material_by_key[key]
            elif '管件法兰' in material_type:
                if not _detail_matches_demand_identity(detail, fitting_identity):
                    continue
                key = ('fitting', material_code, commission_no, commission_date) if preserve_commissions else ('fitting', material_code)
                unique_key = ('fitting', material_unique) if material_unique else None
                if unique_key and unique_key in material_unique_to_key and (material_unique_to_key[unique_key] in material_by_key):
                    target = material_by_key[material_unique_to_key[unique_key]]
                else:
                    if key not in material_by_key:
                        material_by_key[key] = _material_order_row_from_fitting(fitting_by_code.get(material_code, {}), detail, row)
                        material_by_key[key]['_material_order_key'] = _material_order_key_text(key)
                    else:
                        _merge_material_order_detail_quantities(material_by_key[key], detail, include_commission_qty=True)
                    if unique_key:
                        material_unique_to_key[unique_key] = key
                    target = material_by_key[key]
            else:
                continue
            target.setdefault('_related_library_seqs', []).append(library_seq)
            target.setdefault('_related_pre_schedule_seqs', []).append(pre_schedule_seq)
            target.setdefault('_related_weld_rows', []).append(row)
            if preserve_commissions:
                target['防腐委托单号'] = commission_no
                target['委托日期'] = commission_date
    material_rows = list(material_by_key.values())
    material_df = _finalize_anti_corrosion_material_rows(material_rows)
    if material_df.empty:
        return (material_df, pd.DataFrame(), missing_detail_count)
    if preserve_commissions:
        assigned_material_df = material_df.copy()
    else:
        assigned_material_df = _split_anti_corrosion_order_by_material_area(material_df, commission_area, options)
    weld_rows = []
    if not assigned_material_df.empty:
        material_related_welds = {_clean_text_key(row.get('_material_order_key', '')): list(row.get('_related_weld_rows', [])) for row in material_by_key.values() if _clean_text_key(row.get('_material_order_key', ''))}
        for _, material_row in assigned_material_df.iterrows():
            commission_no = _clean_text_key(material_row.get('防腐委托单号', ''))
            commission_date = _clean_text_key(material_row.get('委托日期', ''))
            seen_in_group = {_clean_text_key(row.get('库序号', '')) for row in weld_rows if _clean_text_key(row.get('防腐委托单号', '')) == commission_no and _clean_text_key(row.get('委托日期', '')) == commission_date}
            material_key = _clean_text_key(material_row.get('_material_order_key', ''))
            for weld_row in material_related_welds.get(material_key, []):
                library_seq = _clean_text_key(weld_row.get('库序号', ''))
                if library_seq in seen_in_group:
                    continue
                out = dict(weld_row)
                out['防腐委托单号'] = commission_no
                out['委托日期'] = commission_date
                out[COLUMNS['material_anti_corrosion_status']] = out.get(COLUMNS['material_anti_corrosion_status']) or False
                weld_rows.append(out)
                seen_in_group.add(library_seq)
    assigned_material_df = assigned_material_df.drop(columns=['_material_order_key'], errors='ignore')
    weld_df = pd.DataFrame(weld_rows)
    if not weld_df.empty:
        if '防腐面积' in weld_df.columns:
            weld_df['防腐面积'] = weld_df['防腐面积'].map(lambda value: _format_decimal_value(value, 4))
        leading_cols = ['防腐委托单号', '委托日期', '预排产序号', '防腐面积', '库序号']
        leading_cols = [column for column in leading_cols if column in weld_df.columns]
        remaining_cols = [column for column in weld_df.columns if column not in leading_cols]
        weld_df = weld_df[leading_cols + remaining_cols]
    return (assigned_material_df, weld_df, missing_detail_count)

def generate_anti_corrosion_schedule_from_database(project, commission_area=1500, selected_library_seqs=None, selection_mode='auto', persist=True, **options):
    ensure_project_tables(project)
    with using_project_tables(project):
        pre_df = options.pop('pre_schedule_dataframe', None)
        if pre_df is None:
            pre_df, _, _ = _source_dataframe(project, 'pre-schedule', 'anti-corrosion-pre-schedule', WeldPreScheduleRow, sheet_name='预排产匹配结果')
        if pre_df.empty:
            raise ValueError('数据库中没有防腐预排产匹配结果，无法生成防腐委托')
        selected_values = [str(value or '').strip() for value in selected_library_seqs or [] if str(value or '').strip()]
        selection_mode = str(selection_mode or 'auto').strip().lower()
        if selection_mode not in {'auto', 'manual'}:
            raise ValueError('防腐委托选择方式无效')
        if selection_mode == 'manual' and (not selected_values):
            raise ValueError('手动选择模式下请至少选择一条防腐预排产记录')
        if selected_values:
            if '库序号' not in pre_df.columns:
                raise ValueError('防腐预排产匹配结果缺少库序号，无法按选中记录生成防腐委托')
            selected_set = set(selected_values)
            pre_df = pre_df.loc[pre_df['库序号'].fillna('').astype(str).str.strip().isin(selected_set)].copy()
        if pre_df.empty:
            raise ValueError('选中的预排产记录不存在，无法生成防腐委托')
        if '预排产状态' in pre_df.columns:
            schedulable_mask = pre_df['预排产状态'].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)
            pre_df = pre_df.loc[schedulable_mask].copy()
        if pre_df.empty:
            raise ValueError('没有可生成委托的可预排产记录')
        detail_df = _anti_corrosion_match_detail_dataframe(project)
        pipe_df, _, _ = _source_dataframe(project, 'library', 'pipe-library', PipeMaterialRow)
        fitting_df, _, _ = _source_dataframe(project, 'library', 'fitting-library', FittingMaterialRow)
        anti_pipe_df, _, _ = _source_dataframe(project, 'library', 'anti-pipe-library', PipeMaterialRow)
        anti_fitting_df, _, _ = _source_dataframe(project, 'library', 'anti-fitting-library', FittingMaterialRow)
        if pipe_df.empty:
            pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='pipe-library')
        if fitting_df.empty:
            fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='fitting-library')
        if anti_pipe_df.empty:
            anti_pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='anti-pipe-library')
        if anti_fitting_df.empty:
            anti_fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='anti-fitting-library')
        material_df, weld_order_df, missing_detail_count = _build_anti_corrosion_material_and_weld_orders(pre_df, detail_df, pipe_df, fitting_df, anti_pipe_df, anti_fitting_df, commission_area=commission_area, options=options)
        if material_df.empty:
            if missing_detail_count:
                raise ValueError('选中的防腐焊口缺少材料匹配明细，请先执行材料匹配与锁定')
            raise ValueError('选中的防腐焊口对应材料已在防腐库中，无需生成防腐委托')
        if weld_order_df.empty:
            raise ValueError('未找到材料单对应的焊口记录，无法生成防腐焊口单')
        output_files = []
        commission_dates = [value for value in material_df.get('委托日期', pd.Series(dtype=str)).fillna('').astype(str).str.strip().tolist() if value]
        for commission_date in dict.fromkeys(commission_dates):
            material_part = material_df.loc[material_df['委托日期'].fillna('').astype(str).str.strip().eq(commission_date)].copy()
            weld_part = weld_order_df.loc[weld_order_df['委托日期'].fillna('').astype(str).str.strip().eq(commission_date)].copy()
            output_files.append({'plan_key': 'anti-corrosion', 'plan_name': '防腐', 'plan_date': commission_date or datetime.now().strftime('%Y%m%d'), 'file_name': ANTI_CORROSION_MATERIAL_ORDER_FILE_NAME, 'sheets': {ANTI_CORROSION_MATERIAL_ORDER_SHEET_NAME: material_part}, 'record': True, 'master': False})
            output_files.append({'plan_key': 'anti-corrosion', 'plan_name': '防腐', 'plan_date': commission_date or datetime.now().strftime('%Y%m%d'), 'file_name': ANTI_CORROSION_WELD_ORDER_FILE_NAME, 'sheets': {ANTI_CORROSION_WELD_ORDER_SHEET_NAME: weld_part}, 'record': True, 'master': True})
        result = {'pre_schedule_count': len(pre_df), 'summary_count': len(weld_order_df), 'material_count': len(material_df), 'commission_area': commission_area, 'commission_file_count': len(output_files), 'commission_dates': list(dict.fromkeys((item['plan_date'] for item in output_files)))}
        result['_output_files'] = output_files
        return result

def _welding_output_files(plan_date, all_extractions, cut_date=None):
    weld_date_value = future_schedule._parse_schedule_date(plan_date)
    cut_date_value = future_schedule._parse_schedule_date(cut_date) if cut_date else future_schedule._previous_schedule_date(weld_date_value, days=future_schedule.DEFAULT_CUTTING_LEAD_DAYS)
    extraction_sheets = {str(item['info']['抽取次数']): future_schedule._build_welding_plan_for_sheet(str(item['info']['抽取次数']), item['data'], cut_date_value, weld_date_value) for item in all_extractions}
    files = {'管段焊口表.xlsx': extraction_sheets}
    return [{'plan_key': 'welding', 'plan_name': '焊接', 'plan_date': plan_date, 'weld_date': future_schedule._date_text(weld_date_value), 'cut_date': future_schedule._date_text(cut_date_value), 'file_name': file_name, 'sheets': sheets or {'Sheet1': pd.DataFrame()}, 'record': True} for file_name, sheets in files.items()]

def _welding_primary_output_files(plan_date, all_extractions, cut_date=None):
    return [output_file for output_file in _welding_output_files(plan_date, all_extractions, cut_date=cut_date) if output_file['file_name'] == WELDING_PRIMARY_PLAN_FILE_NAME]

def _build_cutting_plan_for_sheet(sheet_name, weld_df, cut_date):
    out = weld_df.copy()
    if out.empty:
        return out
    out = out.drop(columns=['排产单号', *CUTTING_HIDDEN_DATA_COLUMNS], errors='ignore')
    out[future_schedule.CUT_ORDER_NO_COL] = f'QG-{future_schedule._date_text(cut_date)}-{sheet_name}'
    out[future_schedule.CUT_DATE_COL] = future_schedule._date_text(cut_date)
    out[future_schedule.SOURCE_SHEET_COL] = str(sheet_name)
    for side in (1, 2):
        unit_column = f'单位{side}'
        if unit_column not in out.columns:
            continue
        mark_column = COLUMNS[f'material_no_{side}']
        if mark_column not in out.columns:
            continue
        generated = out[mark_column].map(future_schedule._material_units_for_side)
        empty_mask = out[unit_column].fillna('').astype(str).str.strip().eq('')
        out.loc[empty_mask, unit_column] = generated.loc[empty_mask]
    leading_columns = [future_schedule.CUT_ORDER_NO_COL, future_schedule.CUT_DATE_COL, future_schedule.SOURCE_SHEET_COL]
    return out[[*leading_columns, *[column for column in out.columns if column not in leading_columns]]]

def _cutting_primary_output_files(cut_date, weld_date, all_extractions):
    plan_sheets = {str(item['info']['抽取次数']): _build_cutting_plan_for_sheet(str(item['info']['抽取次数']), item['data'], future_schedule._parse_schedule_date(cut_date)) for item in all_extractions}
    return [{'plan_key': 'cutting', 'plan_name': '下料', 'plan_date': cut_date, 'file_name': CUTTING_PRIMARY_PLAN_FILE_NAME, 'sheets': plan_sheets or {'Sheet1': pd.DataFrame()}, 'record': True}]

def generate_cutting_schedule_from_database(project, cut_date=None, target_diameter=None, orders_per_day=None, persist=True, **options):
    ensure_project_tables(project)
    with using_project_tables(project):
        pre_df, _, _ = _source_dataframe(project, 'pre-schedule', 'weld-pre-schedule', WeldPreScheduleRow, sheet_name='预排产匹配结果')
        if pre_df.empty:
            raise ValueError('数据库中没有下料预排产结果，请先生成下料预排产')
        if STATUS_COL in pre_df.columns:
            pre_df = pre_df.loc[pre_df[STATUS_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)].copy()
        if pre_df.empty:
            raise ValueError('数据库中没有可生成下料排产的预排产焊口')
        selection_mode = str(options.get('selection_mode') or options.get('selectionMode') or 'auto').strip().lower()
        if selection_mode not in {'auto', 'manual'}:
            raise ValueError('下料排产选择方式无效')
        selected_values = {str(value or '').strip() for value in options.get('selected_library_seqs') or options.get('selectedLibrarySeqs') or [] if str(value or '').strip()}
        if selection_mode == 'manual':
            if not selected_values:
                raise ValueError('手动选择模式下请至少选择一条下料预排产记录')
            seq_col = COLUMNS['library_seq']
            if seq_col not in pre_df.columns:
                raise ValueError('下料预排产结果缺少库序号，无法按选中记录生成下料排产单')
            pre_df = pre_df.loc[pre_df[seq_col].fillna('').astype(str).str.strip().isin(selected_values)].copy()
            if pre_df.empty:
                raise ValueError('选中的下料预排产记录不存在或不可排产')
        date_mode = str(options.get('dateMode') or 'auto').strip().lower()
        skip_holidays = future_schedule._to_bool(options.get('skipHolidays'))
        holidays = set(future_schedule._split_date_list(options.get('holidayDates')))
        canceled_weekends = set(future_schedule._split_date_list(options.get('canceledWeekendDates')))
        max_days = options.get('maxDays')
        if str(max_days or '').strip() == '':
            max_days = None
        if date_mode == 'manual':
            cut_dates = future_schedule._manual_weld_dates(options.get('manualWeldDates'), skip_holidays, holidays, canceled_weekends)
            if not cut_dates:
                raise ValueError('手动选择日期为空，或已全部被节假日规则过滤')
        else:
            start_value = options.get('weldStartDate') or cut_date
            cut_start = future_schedule._parse_schedule_date(start_value) if start_value else datetime.now().date()
            cut_dates = future_schedule._auto_weld_dates(cut_start, max_days, skip_holidays, holidays, canceled_weekends)
        target = float(target_diameter or EXTRACT['target_diameter'])
        orders = int(orders_per_day or EXTRACT['num_extractions'])
        schedule_source_df = _cutting_schedule_source_from_master(project, pre_df)
        work_df = sort_and_clean_data(schedule_source_df, COLUMNS['diameter'], COLUMNS['completed_flag'])
        output_files = []
        total_order_count = 0
        total_weld_count = 0
        planned_dates = []
        for cut_date_value in cut_dates:
            cut_text = future_schedule._date_text(cut_date_value)
            all_extractions = extract_welds_multiple_times(work_df, num_extractions=orders, target_diameter=target, diameter_column=COLUMNS['diameter'], completed_flag_column=COLUMNS['completed_flag'], order_date=cut_text)
            if not all_extractions:
                break
            output_files.extend(_cutting_primary_output_files(cut_text, cut_text, all_extractions))
            total_order_count += len(all_extractions)
            total_weld_count += int(sum((len(item['data']) for item in all_extractions)))
            planned_dates.append(cut_text)
            remaining_count = int(((work_df['_run_picked'] == False) & (work_df[COLUMNS['completed_flag']] == False)).sum())
            if remaining_count == 0:
                break
        if not output_files:
            raise ValueError('没有可抽取焊口')
        return {'plan_dates': planned_dates, 'planned_day_count': len(planned_dates), 'order_count': total_order_count, 'weld_count': total_weld_count, **({'_output_files': output_files} if not persist else {})}

def generate_welding_schedule_from_database(project, weld_date=None, target_diameter=None, orders_per_day=None, persist=True, **options):
    ensure_project_tables(project)
    with using_project_tables(project):
        pre_df, _, _ = _source_dataframe(project, 'pre-schedule', 'welding-pre-schedule', WeldPreScheduleRow, sheet_name='预排产匹配结果')
        if pre_df.empty:
            raise ValueError('数据库中没有焊接预排产结果，请先生成焊接预排产')
        if STATUS_COL in pre_df.columns:
            pre_df = pre_df.loc[pre_df[STATUS_COL].fillna('').astype(str).str.strip().eq(MATCHED_STATUS)].copy()
        if pre_df.empty:
            raise ValueError('数据库中没有可生成焊接排产的预排产焊口')
        target = float(target_diameter or EXTRACT['target_diameter'])
        orders = int(orders_per_day or EXTRACT['num_extractions'])
        date_mode = str(options.get('dateMode') or 'auto').strip().lower()
        skip_holidays = future_schedule._to_bool(options.get('skipHolidays'))
        holidays = set(future_schedule._split_date_list(options.get('holidayDates')))
        canceled_weekends = set(future_schedule._split_date_list(options.get('canceledWeekendDates')))
        max_days = options.get('maxDays')
        master_dates = _master_welding_date_values(project)
        if date_mode == 'manual':
            weld_dates = future_schedule._manual_weld_dates(options.get('manualWeldDates'), skip_holidays, holidays, canceled_weekends)
            if not weld_dates:
                raise ValueError('手动选择日期为空，或已全部被节假日规则过滤')
        elif master_dates:
            start_value = options.get('weldStartDate') or weld_date
            start_date = future_schedule._parse_schedule_date(start_value) if start_value else None
            weld_dates = [date for date in master_dates if start_date is None or date >= start_date]
            if max_days not in (None, ''):
                weld_dates = weld_dates[:int(max_days)]
        else:
            start_value = options.get('weldStartDate') or weld_date
            weld_start = future_schedule._parse_schedule_date(start_value) if start_value else datetime.now().date()
            weld_dates = future_schedule._auto_weld_dates(weld_start, max_days, skip_holidays, holidays, canceled_weekends)
        output_files = []
        planned_dates = []
        total_order_count = 0
        total_weld_count = 0
        work_df = sort_and_clean_data(pre_df, COLUMNS['diameter'], COLUMNS['completed_flag'])
        for weld_date_value in weld_dates:
            plan_date = future_schedule._date_text(weld_date_value)
            day_df = _filter_pre_schedule_for_master_weld_date(project, work_df, plan_date) if master_dates else work_df
            if day_df.empty:
                continue
            all_extractions = extract_welds_multiple_times(day_df, num_extractions=orders, target_diameter=target, diameter_column=COLUMNS['diameter'], completed_flag_column=COLUMNS['completed_flag'], order_date=plan_date)
            if not all_extractions:
                continue
            output_files.extend(_welding_primary_output_files(plan_date, all_extractions))
            planned_dates.append(plan_date)
            total_order_count += len(all_extractions)
            total_weld_count += int(sum((len(item['data']) for item in all_extractions)))
            if not master_dates:
                remaining_count = int(((work_df['_run_picked'] == False) & (work_df[COLUMNS['completed_flag']] == False)).sum())
                if remaining_count == 0:
                    break
        if not planned_dates:
            raise ValueError('没有可抽取焊口')
        return {'plan_date': planned_dates[0], 'plan_dates': planned_dates, 'planned_day_count': len(planned_dates), 'order_count': total_order_count, 'weld_count': total_weld_count, **({'_output_files': output_files} if not persist else {})}

def _future_schedule_candidate_welds(project, selected_library_seqs=None, selection_mode='auto'):
    weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
    if weld_df.empty:
        weld_df = _model_dataframe(WeldLibraryRow, project, source_file__source_key='weld-library')
    if weld_df.empty:
        raise ValueError('数据库中预制焊口库为空，无法生成总排产计划')
    arrival_col = COLUMNS['material_arrival_status']
    if arrival_col not in weld_df.columns:
        return weld_df.iloc[0:0].copy()
    candidate_df = pre_matcher._filter_truthy_statuses(weld_df, [arrival_col])
    completed_col = COLUMNS['completed_flag']
    if completed_col not in candidate_df.columns:
        return candidate_df.iloc[0:0].copy()
    candidate_df = candidate_df.loc[~pre_matcher._to_bool_series(candidate_df[completed_col])].copy()
    selection_mode = str(selection_mode or 'auto').strip().lower()
    selected_values = {str(value or '').strip() for value in selected_library_seqs or [] if str(value or '').strip()}
    if selection_mode == 'manual':
        if not selected_values:
            raise ValueError('手动选择模式下请至少选择一条材料已到货且尚未焊接的焊口')
        seq_col = COLUMNS['library_seq']
        if seq_col not in candidate_df.columns:
            raise ValueError('预制焊口库缺少库序号，无法按选中焊口生成总排产计划')
        candidate_df = candidate_df.loc[candidate_df[seq_col].fillna('').astype(str).str.strip().isin(selected_values)].copy()
    return candidate_df

def generate_future_schedule_from_database(project, persist=True, **options):
    ensure_project_tables(project)
    with using_project_tables(project):
        pre_df = _future_schedule_candidate_welds(project, selected_library_seqs=options.get('selectedLibrarySeqs'), selection_mode=options.get('selectionMode', 'auto'))
        if pre_df.empty:
            raise ValueError('数据库中没有材料到货状态为真且材料焊接状态不为真的可排产焊口')
        completed_keys = _completed_weld_keys_from_database(project)
        available_df, completed_count = future_schedule._remove_completed_welds(pre_df, completed_keys)
        available_df = future_schedule._ensure_completed_column(available_df)
        work_df = sort_and_clean_data(available_df, COLUMNS['diameter'], COLUMNS['completed_flag'])
        weld_start = future_schedule._parse_schedule_date(options.get('weldStartDate')) if options.get('weldStartDate') else datetime.now().date() + timedelta(days=1)
        target = float(options.get('targetDiameter') or DEFAULT_MASTER_CUTTING_WELDING_DIAMETER)
        if target > 300:
            raise ValueError('每张工作表目标寸径不能超过滚动计划最大值 300')
        orders = int(options.get('ordersPerDay') or EXTRACT['num_extractions'])
        date_mode = str(options.get('dateMode') or 'auto').strip().lower()
        max_days = options.get('maxDays')
        skip_holidays = future_schedule._to_bool(options.get('skipHolidays'))
        holidays = set(future_schedule._split_date_list(options.get('holidayDates')))
        canceled_weekends = set(future_schedule._split_date_list(options.get('canceledWeekendDates')))
        cutting_lead_days = options.get('cuttingLeadDays')
        cutting_lead_days = future_schedule.DEFAULT_CUTTING_LEAD_DAYS if cutting_lead_days in (None, '') else max(int(cutting_lead_days), 0)
        anti_corrosion_lead_days = options.get('antiCorrosionLeadDays')
        anti_corrosion_lead_days = 1 if anti_corrosion_lead_days in (None, '') else max(int(anti_corrosion_lead_days), 0)
        if date_mode == 'manual':
            weld_dates = future_schedule._manual_weld_dates(options.get('manualWeldDates'), skip_holidays, holidays, canceled_weekends)
            if not weld_dates:
                raise ValueError('手动选择日期为空，或已全部被节假日规则过滤')
        else:
            weld_dates = future_schedule._auto_weld_dates(weld_start, max_days, skip_holidays, holidays, canceled_weekends)
        weld_date_iter = iter(weld_dates)
        first_weld_date = next(weld_date_iter, None)
        if first_weld_date is None:
            raise ValueError('没有可用于总排产的焊接日期')
        weld_dates = chain((first_weld_date,), weld_date_iter)
        master_rows = []
        planned_days = 0
        output_files = []
        schedule_batches = []
        deferred_anti_output_files = []
        process_sequence = project_process_sequence(project)
        anti_status_col = COLUMNS['material_anti_corrosion_status']
        anti_completed = pre_matcher._to_bool_series(available_df[anti_status_col]) if anti_status_col in available_df.columns else pd.Series(False, index=available_df.index)
        needs_anti_df = available_df.loc[~anti_completed].copy()
        if not needs_anti_df.empty:
            anti_pre_result = match_anti_corrosion_pre_schedule_from_database(project, persist=False)
            anti_pre_df = anti_pre_result.pop('_result_df', pd.DataFrame())
            selected_seqs = needs_anti_df[COLUMNS['library_seq']].fillna('').astype(str).str.strip().tolist()
            if process_sequence == 'coating_before_welding':
                first_cut_date = future_schedule._previous_schedule_date(first_weld_date, days=cutting_lead_days, skip_holidays=skip_holidays, holiday_dates=holidays, canceled_weekend_dates=canceled_weekends)
                first_anti_date = future_schedule._previous_schedule_date(first_cut_date, days=anti_corrosion_lead_days, skip_holidays=skip_holidays, holiday_dates=holidays, canceled_weekend_dates=canceled_weekends)
            else:
                first_anti_date = first_weld_date
            anti_result = generate_anti_corrosion_schedule_from_database(project, commission_area=options.get('commissionArea') or DEFAULT_MASTER_ANTI_CORROSION_AREA, selected_library_seqs=selected_seqs, selection_mode='manual', persist=False, pre_schedule_dataframe=anti_pre_df, dateMode='auto', weldStartDate=future_schedule._date_text(first_anti_date), maxDays=max_days, skipHolidays=skip_holidays, holidayDates=options.get('holidayDates'), canceledWeekendDates=options.get('canceledWeekendDates'))
            anti_output_files = anti_result.pop('_output_files', [])
            if process_sequence == 'coating_before_welding':
                output_files.extend(anti_output_files)
            else:
                deferred_anti_output_files = anti_output_files
        for weld_date in weld_dates:
            cut_date = future_schedule._previous_schedule_date(weld_date, days=cutting_lead_days, skip_holidays=skip_holidays, holiday_dates=holidays, canceled_weekend_dates=canceled_weekends)
            all_extractions = extract_welds_multiple_times(work_df, num_extractions=orders, target_diameter=target, diameter_column=COLUMNS['diameter'], completed_flag_column=COLUMNS['completed_flag'], order_date=future_schedule._date_text(weld_date))
            if not all_extractions:
                break
            weld_text = future_schedule._date_text(weld_date)
            cut_text = future_schedule._date_text(cut_date)
            schedule_batches.append((cut_text, weld_text, all_extractions))
            future_schedule._append_master_rows(master_rows, all_extractions, cut_date, weld_date, cutting_lead_days)
            planned_days += 1
            remaining_count = int(((work_df['_run_picked'] == False) & (work_df[COLUMNS['completed_flag']] == False)).sum())
            if remaining_count == 0:
                break
        for cut_text, weld_text, all_extractions in schedule_batches:
            output_files.extend(_cutting_primary_output_files(cut_text, weld_text, all_extractions))
        for cut_text, weld_text, all_extractions in schedule_batches:
            output_files.extend(_welding_primary_output_files(weld_text, all_extractions, cut_date=cut_text))
        if deferred_anti_output_files:
            output_files.extend(deferred_anti_output_files)
        master_df = pd.DataFrame(master_rows)
        result = {'pre_schedule_count': len(pre_df), 'completed_weld_count': completed_count, 'planned_weld_count': int(sum((row.get('焊口数量', 0) for row in master_rows))), 'planned_day_count': planned_days}
        result['_output_files'] = output_files
        return result
