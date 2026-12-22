"""Copied pure pre-schedule workflows, backed by CMS form adapters."""
from .algorithms.anti_corrosion import pre_schedule_matcher as anti_pre_matcher
from .algorithms.cutting import weld_pre_schedule_matcher as pre_matcher
from .algorithms.cutting.cutting_config import MATCHED_STATUS
from .algorithms.welding.weld_config import COLUMNS
from .form_frames import (_source_dataframe,_model_dataframe,sync_dataframes,
    ensure_project_tables,using_project_tables)
from .preschedule_jobs import project_process_sequence, _planned_library_seqs
WeldLibraryRow='WeldLibraryRow'
PipeMaterialRow='PipeMaterialRow'
FittingMaterialRow='FittingMaterialRow'
PRE_SCHEDULE_MODELS={'*':'WeldPreScheduleRow'}

def _filter_dataframe_to_library_seqs(dataframe, library_seqs):
    if dataframe.empty or not library_seqs or '库序号' not in dataframe.columns:
        return dataframe.iloc[0:0].copy()
    return dataframe.loc[dataframe['库序号'].fillna('').astype(str).str.strip().isin(library_seqs)].copy()

def match_anti_corrosion_pre_schedule_from_database(
    project,
    only_auto_weld=False,
    concentration_dimension=None,
    concentration_threshold_percent=None,
    persist=True,
):
    ensure_project_tables(project)
    with using_project_tables(project):
        weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
        pipe_df, _, _ = _source_dataframe(project, 'library', 'pipe-library', PipeMaterialRow)
        fitting_df, _, _ = _source_dataframe(project, 'library', 'fitting-library', FittingMaterialRow)
        if weld_df.empty:
            weld_df = _model_dataframe(WeldLibraryRow, project, source_file__source_key='weld-library')
        if pipe_df.empty:
            pipe_df = _model_dataframe(PipeMaterialRow, project, source_file__source_key='pipe-library')
        if fitting_df.empty:
            fitting_df = _model_dataframe(FittingMaterialRow, project, source_file__source_key='fitting-library')
        if weld_df.empty:
            raise ValueError('数据库中预制焊口库为空，无法生成防腐预排产')

        anti_input = weld_df
        if project_process_sequence(project) != 'coating_before_welding':
            # The original helper selects unwelded rows; coating may instead follow welding.
            anti_input = weld_df.copy()
            anti_input[COLUMNS['completed_flag']] = False
        result = anti_pre_matcher.match_anti_corrosion_pre_schedule_dataframes(
            anti_input,
            pipe_df,
            fitting_df,
            only_auto_weld=only_auto_weld,
            concentration_dimension=concentration_dimension,
            concentration_threshold_percent=concentration_threshold_percent,
        )
        if project_process_sequence(project) != 'coating_before_welding' and COLUMNS['completed_flag'] in weld_df.columns:
            original_status = dict(zip(weld_df[COLUMNS['library_seq']].astype(str), weld_df[COLUMNS['completed_flag']]))
            result['result_df'][COLUMNS['completed_flag']] = result['result_df'][COLUMNS['library_seq']].astype(str).map(original_status)
        if project_process_sequence(project) == 'welding_before_coating':
            planned_seqs = _planned_library_seqs(project, 'weld_date', 'anti_corrosion_date')
            if planned_seqs:
                result['result_df'] = _filter_dataframe_to_library_seqs(result['result_df'], planned_seqs)
        if persist:
            sync_dataframes(
                project,
                'pre-schedule',
                'anti-corrosion-pre-schedule',
                '防腐预排产匹配结果.xlsx',
                'database://pre-schedule/anti-corrosion-pre-schedule/防腐预排产匹配结果.xlsx',
                {
                    '预排产匹配结果': result['result_df'],
                },
                PRE_SCHEDULE_MODELS,
            )
        payload = {
            key: value
            for key, value in result.items()
            if key not in {'result_df'}
        }
        if not persist:
            payload['_result_df'] = result['result_df']
        return payload

def match_weld_pre_schedule_from_database(
    project,
    only_auto_weld=None,
    ignore_anti_corrosion_status=False,
    concentration_dimension=None,
    concentration_threshold_percent=None,
):
    ensure_project_tables(project)
    with using_project_tables(project):
        weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
        if weld_df.empty:
            raise ValueError('数据库中预制焊口库为空，无法生成预排产')

        candidate_df = pre_matcher._prepare_uncompleted_welds(weld_df, only_auto_weld=False)
        required_statuses = [COLUMNS['material_arrival_status']]
        if project_process_sequence(project) == 'coating_before_welding':
            required_statuses.append(COLUMNS['material_anti_corrosion_status'])
        candidate_df = pre_matcher._filter_truthy_statuses(candidate_df, required_statuses)
        cutting_col = COLUMNS['material_cutting_status']
        if cutting_col not in candidate_df.columns:
            candidate_df = candidate_df.iloc[0:0].copy()
        else:
            candidate_df = candidate_df.loc[~pre_matcher._to_bool_series(candidate_df[cutting_col])].copy()
        all_df = candidate_df.copy()
        all_df[pre_matcher.MATCH_SEQ_COL] = range(1, len(all_df) + 1)
        all_df[pre_matcher.STATUS_COL] = MATCHED_STATUS
        all_df[pre_matcher.REASON_COL] = ''

        sync_dataframes(
            project,
            'pre-schedule',
            'weld-pre-schedule',
            '焊口预排产匹配结果.xlsx',
            'database://pre-schedule/weld-pre-schedule/焊口预排产匹配结果.xlsx',
            {'预排产匹配结果': all_df},
            PRE_SCHEDULE_MODELS,
        )
        return {
            'candidate_count': len(candidate_df),
            'pre_schedule_count': len(all_df),
            'rejected_count': 0,
            'detail_count': 0,
        }

def match_welding_pre_schedule_from_database(project):
    ensure_project_tables(project)
    with using_project_tables(project):
        weld_df, _, _ = _source_dataframe(project, 'library', 'weld-library', WeldLibraryRow)
        if weld_df.empty:
            raise ValueError('数据库中预制焊口库为空，无法生成焊接预排产')

        candidate_df = pre_matcher._prepare_uncompleted_welds(weld_df, only_auto_weld=False)
        planned_seqs = _planned_library_seqs(project, 'cut_date', 'weld_date')
        if planned_seqs:
            candidate_df = _filter_dataframe_to_library_seqs(candidate_df, planned_seqs)
        required_statuses = [COLUMNS['material_arrival_status'], COLUMNS['material_cutting_status']]
        if project_process_sequence(project) == 'coating_before_welding':
            required_statuses.append(COLUMNS['material_anti_corrosion_status'])
        candidate_df = pre_matcher._filter_truthy_statuses(candidate_df, required_statuses)
        result_df = candidate_df.copy()
        result_df[pre_matcher.MATCH_SEQ_COL] = range(1, len(result_df) + 1)
        result_df[pre_matcher.STATUS_COL] = MATCHED_STATUS
        result_df[pre_matcher.REASON_COL] = ''

        sync_dataframes(
            project,
            'pre-schedule',
            'welding-pre-schedule',
            '焊接预排产结果.xlsx',
            'database://pre-schedule/welding-pre-schedule/焊接预排产结果.xlsx',
            {'预排产匹配结果': result_df},
            PRE_SCHEDULE_MODELS,
        )
        return {
            'candidate_count': len(candidate_df),
            'pre_schedule_count': len(result_df),
            'rejected_count': 0,
        }
