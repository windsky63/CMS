"""Bounded, permission-scoped construction analytics over CMS role bindings."""
from collections import defaultdict
import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from django.core.exceptions import ValidationError
from django.utils import timezone
from .analytics_schema import METRICS, GROUPS, SOURCES, TYPES, DATE_RANGES, SORTS, resolve_query
from .dashboard import authorize_panel
from .services import Repository


def number(value):
    try:
        result=Decimal(str(value or 0))
        return max(Decimal(0),result) if result.is_finite() else Decimal(0)
    except (InvalidOperation,TypeError):return Decimal(0)


def day(value):
    try:
        value=str(value or '')
        return date.fromisoformat(value if '-' in value else f'{value[:4]}-{value[4:6]}-{value[6:8]}')
    except ValueError:return None


def calendar_dates(value):
    if isinstance(value,str):
        try:value=json.loads(value)
        except ValueError:raise ValidationError('排产策略日期列表格式无效')
    if value is None:return set()
    if not isinstance(value,list) or any(not isinstance(item,str) or day(item) is None for item in value):raise ValidationError('排产策略日期列表格式无效')
    return {day(item).isoformat() for item in value}


def validate(options):
    if not isinstance(options,dict) or set(options)-{'query','chart','comparePrevious','target'}:raise ValidationError('施工分析配置无效')
    try:query=resolve_query(options.get('query',{}),today=timezone.localdate())
    except (ValueError,TypeError) as exc:raise ValidationError(str(exc)) from exc
    chart=options.get('chart','metric')
    if chart not in TYPES or type(options.get('comparePrevious',False))is not bool:raise ValidationError('施工分析显示方式无效')
    target=options.get('target')
    if target is not None:
        if not isinstance(target,dict) or set(target)!={'direction','value'} or target['direction'] not in {'at_least','at_most'}:raise ValidationError('目标配置无效')
        try:value=Decimal(str(target['value']))
        except (InvalidOperation, ValueError, TypeError):raise ValidationError('目标值须为数字')
        if not value.is_finite() or not 0<=value<=10**15:raise ValidationError('目标值超出范围')
    if options.get('comparePrevious') and not {'date_from','date_to'}<=set(query['filters']):raise ValidationError('前期对比须指定固定或滚动日期范围')
    if chart in {'pie','donut'} and METRICS[query['metric']][1]=='%':raise ValidationError('百分比指标不能相加生成饼图占比')
    return query


def authorize(ctx,options=None):
    authorize_panel(ctx)
    from pipecloud.services.rbac import require_permission
    require_permission(ctx.user,ctx.project,'dashboard.view')
    validate(options or {})


def authorize_catalog(ctx, arguments):
    authorize_panel(ctx)
    from pipecloud.services.rbac import require_permission
    require_permission(ctx.user,ctx.project,'dashboard.view')
    if arguments:raise ValidationError('指标目录不接受额外参数')


def catalog(ctx, arguments):
    authorize_catalog(ctx, arguments)
    return {'metrics':{key:{'title':value[0],'unit':value[1]} for key,value in METRICS.items()},
            'groups':GROUPS,'sources':SOURCES,'types':TYPES,'dateRanges':DATE_RANGES,'sorts':SORTS,
            'extension':'pipecloud.analytics',
            'example':{'kind':'extension','extension':'pipecloud.analytics','options':{'query':{'source':'welds','metric':'diameter_completion_rate','groupBy':'unit','filters':{}},'chart':'bar'}},
            'notes':'初始化仅支持 weld_count/diameter_total；plans 仅按 none/weld_date 分组和日期筛选；actuals 仅支持 weld_count/completed_count/diameter_total/completed_diameter，按 completed_date 或业务维度分组。due_count/overdue_count/plan_achievement_rate/capacity_load_rate 仅用于 plans。comparePrevious 须指定日期范围。饼图不能使用百分比指标。'}


def tool_query(ctx, arguments):
    return query(ctx, arguments)


def records(ctx,role):
    repo=Repository(ctx.project,ctx.user,role)
    rows=repo.rows(limit=50001)
    if len(rows)>50000:raise ValidationError('施工分析单个来源超过 50000 条，请先拆分业务范围')
    return [row['values'] for row in rows]


def query(ctx,options,*,page=1,details=None):
    authorize(ctx,options)
    spec=validate(options);source=spec['source'];today=timezone.localdate()
    rows=records(ctx,'InitializationWeldRow' if source=='initialization' else 'MasterScheduleRow' if source=='plans' else 'WeldLibraryRow')
    warnings=[]
    if source!='initialization':
        status={row['library_seq']:row for row in records(ctx,'WeldStatusRow')}
        rows=[{**row,**{key:value for key,value in status.get(row.get('library_seq'),{}).items() if key in {'completed_flag','material_arrival_status','material_anti_corrosion_status','material_cutting_status'}}} for row in rows]
    if source=='plans' or source=='initialization' and spec['groupBy']=='welding_mode':
        modes={row['library_seq']:row.get('welding_mode') for row in records(ctx,'WeldLibraryRow')}
        rows=[{**row,'welding_mode':modes.get(row.get('library_seq'))} for row in rows]
        if source=='initialization':warnings.append('焊接方式关联同序号预制焊口库；未分类的数据归入未填写。')
    if source=='actuals':
        dates={row['library_seq']:row.get('completed_on') for row in records(ctx,'WeldCompletionRecord')}
        rows=[{**row,'completed_date':dates.get(row.get('library_seq'))} for row in rows if row.get('completed_flag') is True]
    # A library sequence is one weld; never multiply it by plan or status joins.
    rows=list({str(row.get('library_seq')):row for row in rows if row.get('library_seq')}.values())
    filters=spec['filters']
    rows=[row for row in rows if all(str(row.get(key) or '')==value for key,value in filters.items() if key in {'unit','pipeline','material'})]
    if source=='actuals':
        missing=sum(day(row.get('completed_date')) is None for row in rows)
        if missing:warnings.append(f'{missing} 个已完成焊口未登记实际完成日期，未计入趋势；不能据此判断零产出。')
        rows=[row for row in rows if day(row.get('completed_date'))]
    date_key='completed_date' if source=='actuals' else 'weld_date'
    rows=[row for row in rows if ('date_from' not in filters or day(row.get(date_key)) is not None and day(row[date_key])>=day(filters['date_from'])) and ('date_to' not in filters or day(row.get(date_key)) is not None and day(row[date_key])<=day(filters['date_to']))]
    metric=spec['metric'];group=spec['groupBy']
    policy=(records(ctx,'ProjectSchedulePolicy') or [{}])[0] if metric=='capacity_load_rate' else {}
    if metric=='capacity_load_rate':
        missing_modes=sum(row.get('welding_mode') not in {'手工焊','普通焊','自动焊'} for row in rows)
        if missing_modes:warnings.append(f'{missing_modes} 个焊口未标明焊接方式，未计入普通焊接负荷。')
        rows=[row for row in rows if row.get('welding_mode') in {'手工焊','普通焊'}]
        warnings.append('产能基准来自当前排产策略，仅表示计划负荷，不代表实测产能，可超过 100%。')
    def measure(values,label=None):
        if not values:return None
        count=len(values);done=[row for row in values if row.get('completed_flag') is True]
        inches=sum((number(row.get('diameter')) for row in values),Decimal(0))
        completed=sum((number(row.get('diameter')) for row in done),Decimal(0))
        flag={'arrival':'material_arrival_status','coating':'material_anti_corrosion_status','cutting':'material_cutting_status'}.get(metric.split('_')[0],'completed_flag')
        matched=sum(row.get(flag) is True for row in values)
        due=[row for row in values if day(row.get('weld_date')) and day(row['weld_date'])<=today]
        due_done=sum(row.get('completed_flag') is True for row in due)
        if metric=='diameter_total':return float(inches)
        if metric=='completed_diameter':return float(completed)
        if metric=='diameter_completion_rate':return float(completed/inches*100) if inches else None
        if metric=='weld_count':return count
        if metric=='due_count':return len(due)
        if metric=='overdue_count':return sum(day(row.get('weld_date')) is not None and day(row['weld_date'])<today and row.get('completed_flag') is not True for row in values)
        if metric=='plan_achievement_rate':return due_done/len(due)*100 if due else None
        if metric=='capacity_load_rate':
            if group=='weld_date' and label is None:return None
            start=end=day(label) if group=='weld_date' else None
            if start is None:start,end=day(filters.get('date_from')),day(filters.get('date_to'))
            if start is None or end is None:return None
            holidays=calendar_dates(policy.get('holiday_dates'));workdays=calendar_dates(policy.get('canceled_weekend_dates'))
            days=0;current=start
            while current<=end:
                if not policy.get('skip_holidays') or current.isoformat() in workdays or current.weekday()<5 and current.isoformat() not in holidays:days+=1
                current+=timedelta(days=1)
            capacity=number(policy.get('target_diameter'))*number(policy.get('orders_per_day'))*days
            return float(inches/capacity*100) if capacity else None
        return matched/count*100 if metric.endswith('_rate') and count else None if metric.endswith('_rate') else matched
    grouped=defaultdict(list)
    for row in rows:
        value=row.get(group) if group!='none' else '全部'
        if group in {'weld_date','completed_date'}:value=day(value).isoformat() if day(value) else '未登记日期'
        grouped[str(value or '未填写')].append(row)
    if not grouped and group=='none':grouped['全部']=[]
    entries=[{'label':label,'value':measure(values,label),'count':len(values)} for label,values in grouped.items()]
    sort=spec.get('sortBy','label')
    entries.sort(key=(lambda row:row['label']) if sort=='label' else (lambda row:float(row['value']) if row['value'] is not None else float('-inf')),reverse=sort=='value_desc')
    if len(entries)>1000:raise ValidationError('分组超过 1000 组，请缩小筛选范围')
    size=spec.get('pageSize',50);page=int(page)
    if not 1<=page<=100000:raise ValidationError('页码无效')
    result={'metric':metric,'metricName':METRICS[metric][0],'unit':METRICS[metric][1],'value':measure(rows),'count':len(rows),'groups':entries[(page-1)*size:page*size],'totalGroups':len(entries),'page':page,'pageSize':size,'warnings':warnings,'resolvedQuery':spec}
    if details is not None:
        values=grouped.get(details,[]) if group!='none' else rows
        result['details']=values[(page-1)*50:page*50];result['detailTotal']=len(values)
    if options.get('target'):
        target=options['target'];value=result['value']
        result['target']={**target,'met':None if value is None else (Decimal(str(value))>=Decimal(str(target['value'])) if target['direction']=='at_least' else Decimal(str(value))<=Decimal(str(target['value'])))}
    if options.get('comparePrevious'):
        start,end=day(filters['date_from']),day(filters['date_to']);length=(end-start).days+1
        previous={**spec,'filters':{**filters,'date_from':(start-timedelta(days=length)).isoformat(),'date_to':(start-timedelta(days=1)).isoformat()}}
        previous.pop('dateRange',None)
        baseline=query(ctx,{'query':previous,'chart':'metric'})['value']
        result['comparison']={'previous':baseline,'delta':result['value']-baseline if result['value'] is not None and baseline is not None else None}
    return result
