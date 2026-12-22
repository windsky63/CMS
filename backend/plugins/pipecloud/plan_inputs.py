"""Authorized form reads used by the original plan-generation rules."""
import pandas as pd

from .algorithms import schedule
from .algorithms.welding.weld_config import COLUMNS
from .form_frames import read, _model_dataframe, _source_dataframe, ensure_project_tables
from .preschedule_algorithms import _filter_dataframe_to_library_seqs
from .services import role_spec


def _master_welding_date_values(project):
    ensure_project_tables(project)
    values = {row['values'].get('weld_date') for row in read('MasterScheduleRow')
              if row['values'].get('weld_date') and not row['values'].get('weld_order_no')}
    return [schedule._parse_schedule_date(value) for value in sorted(values)]


def _filter_pre_schedule_for_master_weld_date(project, frame, weld_date_text):
    ensure_project_tables(project)
    sequences = {row['values']['library_seq'] for row in read('MasterScheduleRow')
                 if row['values'].get('weld_date') == weld_date_text and not row['values'].get('weld_order_no')}
    return _filter_dataframe_to_library_seqs(frame, sequences)


def _completed_weld_keys_from_database(project):
    frame = _model_dataframe('WeldingPlanRow', project)
    column = COLUMNS['completed_flag']
    if frame.empty or column not in frame:
        return set()
    completed = frame.loc[schedule._to_bool_series(frame[column])]
    return set(schedule._build_weld_key(completed)) if not completed.empty else set()


def _anti_corrosion_match_detail_dataframe(project):
    frame, _, _ = _source_dataframe(project, 'pre-schedule', 'material-locking', 'MaterialMatchDetailRow', sheet_name='材料匹配明细')
    return frame


def _cutting_schedule_source_from_master(project, pre_schedule_df):
    ensure_project_tables(project)
    labels = {field['key']: field['label'] for field in role_spec('MasterScheduleRow')['fields']}
    excluded = {'cut_order_no', 'cut_date', 'weld_order_no', 'weld_date', 'stage_payload', 'record_key', 'common_data'}
    masters = {row['values']['library_seq']: {labels[key]: value for key, value in row['values'].items() if key not in excluded}
               for row in read('MasterScheduleRow')}
    statuses = {COLUMNS[key] for key in ('material_arrival_status', 'material_anti_corrosion_status', 'material_cutting_status', 'completed_flag')}
    rows = []
    for row in pre_schedule_df.fillna('').to_dict('records'):
        merged = dict(masters.get(str(row.get(COLUMNS['library_seq']) or '').strip(), {}))
        for column, value in row.items():
            if column in statuses or merged.get(column) in (None, '') or str(merged.get(column)).lower() == 'nan':
                merged[column] = value
        rows.append(merged)
    return pd.DataFrame(rows)


def _enrich_extractions_with_anti_corrosion_references(project, extractions):
    ensure_project_tables(project)
    references = {row['values']['library_seq']: row['values'] for row in read('MasterScheduleRow')}
    result = []
    for extraction in extractions:
        item = dict(extraction)
        frame = extraction['data'].copy()
        frame['防腐委托单号'] = [references.get(str(value).strip(), {}).get('anti_corrosion_order_no', '') for value in frame[COLUMNS['library_seq']]]
        frame['防腐日期'] = [references.get(str(value).strip(), {}).get('anti_corrosion_date', '') for value in frame[COLUMNS['library_seq']]]
        item['data'] = frame
        result.append(item)
    return result
