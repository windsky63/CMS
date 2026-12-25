"""Validated analytic vocabulary retained from the original PipeCloud dashboard."""

from datetime import date, timedelta
from django.utils import timezone

METRICS = {
    'weld_count': ('焊口数量', '个', None),
    'completed_count': ('已焊接数量', '个', 'completed_flag'),
    'completion_rate': ('焊接完成率', '%', 'completed_flag'),
    'arrival_count': ('已到货焊口数', '个', 'material_arrival_status'),
    'arrival_rate': ('焊口材料到货率', '%', 'material_arrival_status'),
    'coating_count': ('已防腐焊口数', '个', 'material_anti_corrosion_status'),
    'coating_rate': ('防腐完成率', '%', 'material_anti_corrosion_status'),
    'cutting_count': ('已下料焊口数', '个', 'material_cutting_status'),
    'cutting_rate': ('下料完成率', '%', 'material_cutting_status'),
    'diameter_total': ('焊口总寸径', '寸径', None),
    'completed_diameter': ('已完成寸径', '寸径', 'completed_flag'),
    'diameter_completion_rate': ('寸径完成率', '%', 'completed_flag'),
    'due_count': ('截至今日应完成焊口数', '个', None),
    'overdue_count': ('逾期未完成焊口数', '个', None),
    'plan_achievement_rate': ('到期计划完成率', '%', None),
    'capacity_load_rate': ('普通焊接计划产能负荷', '%', None),
}

GROUPS = {'none': '汇总', 'unit': '单元', 'pipeline': '管线', 'material': '材质', 'welding_mode': '焊接方式', 'weld_date': '计划焊接日期', 'completed_date': '实际完成日期'}

SOURCES = {'initialization': '焊口初始化数据（导入范围）', 'welds': '当前预制焊口库', 'plans': '总排产计划（计划焊接日期）', 'actuals': '已登记实际完成日期的焊口'}

INITIALIZATION_METRICS = ('weld_count', 'diameter_total')

PLAN_METRICS = {'due_count', 'overdue_count', 'plan_achievement_rate', 'capacity_load_rate'}

DIAMETER_METRICS = {'diameter_total', 'completed_diameter', 'diameter_completion_rate', 'capacity_load_rate'}

FILTERS = ('unit', 'pipeline', 'material', 'date_from', 'date_to')

TYPES = ('metric', 'bar', 'horizontal_bar', 'line', 'area', 'pie', 'donut', 'table')

DATE_RANGES = {'last7': '最近7天', 'last30': '最近30天', 'last90': '最近90天', 'thisWeek': '本周至今', 'thisMonth': '本月至今'}

SORTS = {'label': '分组升序', 'value_desc': '指标从高到低', 'value_asc': '指标从低到高'}

def clean_query(value):
    if not isinstance(value, dict) or set(value) - {'source', 'metric', 'groupBy', 'filters', 'dateRange', 'sortBy', 'pageSize'}:
        raise ValueError('看板查询格式无效')
    source = value.get('source', 'welds')
    metric = value.get('metric')
    group = value.get('groupBy', 'none')
    filters = value.get('filters', {})
    if not all(isinstance(item, str) for item in (source, metric, group)) or source not in SOURCES or metric not in METRICS or group not in GROUPS:
        raise ValueError('看板数据源、指标或分组无效，请先读取看板指标目录')
    if not isinstance(filters, dict) or set(filters) - set(FILTERS):
        raise ValueError('看板筛选条件无效')
    cleaned = {}
    for key, item in filters.items():
        if not isinstance(item, str) or not item.strip() or len(item) > 255:
            raise ValueError('看板筛选值必须是 1 至 255 个字符')
        item = item.strip()
        if key.startswith('date_'):
            try:
                item = date.fromisoformat(item).isoformat()
            except ValueError as exc:
                raise ValueError('日期须使用 YYYY-MM-DD 格式') from exc
        cleaned[key] = item
    if cleaned.get('date_from', '') > cleaned.get('date_to', '9999-12-31'):
        raise ValueError('开始日期不能晚于结束日期')
    date_range = value.get('dateRange')
    if 'dateRange' in value:
        if not isinstance(date_range, str) or date_range not in DATE_RANGES or source in ('welds', 'initialization'):
            raise ValueError('滚动日期范围仅适用于计划或实际完成数据')
        if any(key.startswith('date_') for key in cleaned):
            raise ValueError('滚动日期范围不能与固定起止日期同时使用')
    sort = value.get('sortBy', 'label')
    size = value.get('pageSize', 50)
    if not isinstance(sort, str) or sort not in SORTS or type(size) is not int or not 1 <= size <= 50:
        raise ValueError('排序方式或每页分组数无效（每页1至50组）')
    if source in ('welds', 'initialization') and (group in ('weld_date', 'completed_date') or any(k.startswith('date_') for k in cleaned)):
        raise ValueError('计划日期请使用 plans，实际完成日期请使用 actuals 数据源')
    if source == 'plans' and (group not in ('none', 'weld_date') or any(k in cleaned for k in ('unit', 'pipeline', 'material'))):
        raise ValueError('总排产计划仅支持汇总、计划焊接日期分组和日期筛选')
    if metric in PLAN_METRICS and source != 'plans':
        raise ValueError('计划达成、逾期和产能负荷指标仅支持 plans 数据源')
    if source == 'actuals' and (group == 'weld_date' or metric not in {'weld_count', 'completed_count', 'diameter_total', 'completed_diameter'}):
        raise ValueError('实际完成数据仅支持完成数量、完成寸径及实际日期或业务维度分组')
    if source == 'initialization' and metric not in INITIALIZATION_METRICS:
        raise ValueError('初始化数据仅支持焊口数量、总寸径；完成、到货及排产指标请使用对应业务数据源')
    if metric == 'capacity_load_rate' and group == 'none':
        if not date_range and not all(k in cleaned for k in ('date_from', 'date_to')):
            raise ValueError('产能负荷汇总须指定起止日期')
        if not date_range and (date.fromisoformat(cleaned['date_to']) - date.fromisoformat(cleaned['date_from'])).days >= 366:
            raise ValueError('产能负荷统计范围不能超过366天')
    result = {'source': source, 'metric': metric, 'groupBy': group, 'filters': cleaned}
    for key in ('dateRange', 'sortBy', 'pageSize'):
        if key in value:
            result[key] = value[key]
    return result

def resolve_query(value, today=None):
    query = clean_query(value)
    if 'dateRange' in query:
        today = today or timezone.localdate()
        kind = query['dateRange']
        start = today - timedelta(days=int(kind[4:]) - 1) if kind.startswith('last') else today - timedelta(days=today.weekday()) if kind == 'thisWeek' else today.replace(day=1)
        query['filters'] = {**query['filters'], 'date_from': start.isoformat(), 'date_to': today.isoformat()}
        del query['dateRange']
    return query
