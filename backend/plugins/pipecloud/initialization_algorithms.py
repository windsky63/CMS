"""Copied pure initialization helpers; no legacy models or database access."""
import pandas as pd
from .algorithms import schedule as future_schedule
from .algorithms.welding.weld_config import COLUMNS
from .algorithms.initialization.init_config import COLUMNS as INIT_COLUMNS
from .algorithms.initialization.data_utils import sort_grouped_pipelines
from .algorithms.initialization.auto_weld_split.link_process import process_all_groups
from .algorithms.initialization.auto_weld_split.link_result_filter import LinkResultFilter

def _fill_material_units(dataframe):
    out = dataframe.copy()
    for side in (1, 2):
        unit_column = f'单位{side}'
        mark_column = COLUMNS[f'material_no_{side}']
        generated = (
            out[mark_column].map(future_schedule._material_units_for_side)
            if mark_column in out.columns
            else pd.Series('', index=out.index)
        )
        if unit_column not in out.columns:
            out[unit_column] = generated
            continue
        empty_mask = out[unit_column].fillna('').astype(str).str.strip().eq('')
        out.loc[empty_mask, unit_column] = generated.loc[empty_mask]
    return out

def _coerce_filter_columns(dataframe, filters):
    out = dataframe.copy()
    for column, condition in filters.items():
        if column not in out.columns:
            continue
        if isinstance(condition, tuple) and len(condition) == 3 and condition[0] == 'between':
            out[column] = pd.to_numeric(out[column], errors='coerce')
    return out

def _drop_empty_segment_no(dataframe):
    segment_no_col = INIT_COLUMNS['segment_no']
    if dataframe is None or dataframe.empty or segment_no_col not in dataframe.columns:
        return dataframe
    mask = dataframe[segment_no_col].notna() & dataframe[segment_no_col].astype(str).str.strip().ne('')
    return dataframe.loc[mask].copy()

def _link_division_dataframe(results):
    rows = []
    for result in results or []:
        if result['division']:
            if result['division_type'] == '直接符合':
                division_display = result['shape_sequence']
                detailed_display = result['shape_sequence']
                if 'matched_pattern' in result:
                    detailed_display = f"{detailed_display} [匹配模式: {result['matched_pattern']}]"
            else:
                division_parts = []
                detailed_parts = []
                for sub_path in result['sub_paths']:
                    division_parts.append(sub_path['sub_sequence'])
                    sub_match_info = f"[匹配: {sub_path['matched_pattern']}]" if 'matched_pattern' in sub_path else ''
                    detailed_parts.append(
                        f"{sub_path['sub_sequence']}({'->'.join(sub_path['sub_path'])}){sub_match_info}"
                    )
                division_display = ' -> '.join(division_parts)
                detailed_display = ' ; '.join(detailed_parts)
        else:
            division_display = '无法划分'
            detailed_display = ''

        rows.append({
            '组名称': result['group'],
            '链路序号': result['path_index'],
            '原始链路序号': result.get('original_path_index', ''),
            '切分序号': result.get('split_index', ''),
            '切分原因': result.get('split_by', '无'),
            '是否切分': '是' if result.get('was_split', False) else '否',
            '链路类型': result.get('path_type', ''),
            '链路路径': result['path'],
            '节点数': len(result['path_nodes']),
            '形状序列': result['shape_sequence'],
            '形状序列长度': len(result['shape_sequence'].split('-')),
            'P总长度': result.get('total_p_length', 0),
            'P长度限制': result.get('p_length_limit', 12),
            '划分结果': division_display,
            '详细划分': detailed_display,
            '状态': result['division_type'],
            '匹配模式': result.get('matched_pattern', '') if result.get('is_valid') else '',
            '舍弃节点数': len(result.get('discarded_nodes', [])),
            '舍弃节点索引': ','.join(map(str, result.get('discarded_nodes', []))) if result.get('discarded_nodes') else '',
            '有效子路径数': len(result.get('sub_paths', [])),
        })
    return pd.DataFrame(rows)

def _auto_weld_dataframe(auto_filter_df):
    if auto_filter_df is None or auto_filter_df.empty:
        return pd.DataFrame(columns=list(auto_filter_df.columns) if auto_filter_df is not None else [])

    sorted_auto_df, _, _ = sort_grouped_pipelines(auto_filter_df)
    if sorted_auto_df is None or sorted_auto_df.empty:
        return pd.DataFrame(columns=list(auto_filter_df.columns))

    link_results = process_all_groups(sorted_auto_df)
    link_df = _link_division_dataframe(link_results)
    if link_df.empty:
        return pd.DataFrame(columns=list(sorted_auto_df.columns))

    filter_tool = LinkResultFilter('', '')
    filter_tool.link_results_df = link_df
    filter_tool.filtered_data_df = sorted_auto_df
    filter_tool.analyze_link_results()
    filtered_df = filter_tool.filter_weld_data()
    return filtered_df if filtered_df is not None else pd.DataFrame(columns=list(sorted_auto_df.columns))
