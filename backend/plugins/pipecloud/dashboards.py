"""Read-only stage dashboards based on published sources and current CMS status."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from django.utils import timezone
from . import plan_queries
from .plan_execution import STATUS_FIELDS


def number(value):
    try:
        result = Decimal(str(value or 0))
        return result if result.is_finite() else Decimal(0)
    except InvalidOperation:
        return Decimal(0)


def measure(rows, field):
    unique = {str(row.get('library_seq')): row for row in rows if row.get('library_seq')}
    total = sum((number(row.get('diameter')) for row in unique.values()), Decimal(0))
    completed = sum((number(row.get('diameter')) for row in unique.values() if row.get(field) is True), Decimal(0))
    return {'totalRows': len(unique), 'completedRows': sum(row.get(field) is True for row in unique.values()),
            'totalDiameter': float(total), 'completedDiameter': float(completed),
            'completionRate': float(completed / total * 100) if total else 0}


def query(ctx, key):
    today = timezone.localdate().strftime('%Y%m%d')
    _, plans = plan_queries.rows(ctx, 'PlanRecord')
    plans = [row['values'] for row in plans if row['values'].get('plan_key') == key]
    plans.sort(key=lambda row: row['plan_date'], reverse=True)
    _, sources = plan_queries.rows(ctx, 'DataSourceFile')
    source_ids = {row['values']['source_key']: row['values']['record_key'] for row in sources if row['values'].get('source_type') == 'plan'}
    _, records = plan_queries.rows(ctx, 'WeldingPlanRow')
    by_source = defaultdict(list)
    for row in records:
        by_source[row['values'].get('source_file')].append(row['values'])
    result = {'projectId': ctx.project.pk, 'projectName': ctx.project.project_name, 'updatedAt': timezone.now(),
              'todayDate': today, 'planCount': len(plans), 'todayPlanCount': sum(row['plan_date'] == today for row in plans)}
    daily, history, today_rows = [], [], []
    for plan in plans:
        primary = '防腐焊口单.xlsx' if key == 'anti-corrosion' else '下料排产单.xlsx' if key == 'cutting' else '管段焊口表.xlsx'
        file = next((file for file in plan.get('files', []) if file['name'] == primary), None)
        rows = by_source.get(source_ids.get(file['sourceKey']), []) if file else []
        if plan['plan_date'] < today:
            history.extend(rows)
        elif plan['plan_date'] == today:
            today_rows.extend(rows)
        orders = list(dict.fromkeys(row.get('cut_order_no' if key == 'cutting' else 'weld_order_no' if key == 'welding' else 'anti_corrosion_order_no') for row in rows))
        orders = [order for order in orders if order]
        related = list(dict.fromkeys(row.get('weld_order_no') for row in rows if row.get('weld_order_no')))
        stats = measure(rows, STATUS_FIELDS[key])
        daily.append({'planDate': plan['plan_date'], 'planFolder': plan['plan_folder'], 'fileCount': plan.get('file_count', 0),
                      'fileName': primary, 'orderCount': len(orders), 'orderNumbers': orders, 'orderNumbersText': '、'.join(orders),
                      'relatedOrderNumbersText': '、'.join(related), 'weldCount': stats['totalRows'],
                      'diameterTotal': stats['totalDiameter'], 'updatedAt': plan.get('folder_updated_at'), **stats})
    _, candidates = plan_queries.rows(ctx, 'WeldPreScheduleRow')
    pre_key = {'cutting': 'weld-pre-schedule', 'welding': 'welding-pre-schedule', 'anti-corrosion': 'anti-corrosion-pre-schedule'}[key]
    pre_sources = {row['values']['record_key'] for row in sources if row['values'].get('source_type') == 'pre-schedule' and row['values'].get('source_key') == pre_key}
    candidate_rows = [row['values'] for row in candidates if row['values'].get('source_file') in pre_sources]
    matched = sum(row.get('pre_schedule_status') == '可预排产' for row in candidate_rows)
    result['preSchedule'] = {'total': len(candidate_rows), 'matched': matched, 'unmatched': len(candidate_rows) - matched,
                             'totalCount': len(candidate_rows), 'matchedCount': matched, 'unmatchedCount': len(candidate_rows) - matched}
    if key == 'welding':
        _, library = plan_queries.rows(ctx, 'WeldLibraryRow')
        result.update(measure([row['values'] for row in library], 'completed_flag'))
        for prefix, selected in (('history', history), ('today', today_rows)):
            result.update({prefix + field[0].upper() + field[1:]: value for field, value in measure(selected, 'completed_flag').items()})
        result.update(historyPlanCount=sum(row['plan_date'] < today for row in plans), recentPlans=daily[:8])
    elif key == 'cutting':
        result.update(orderCount=sum(row['orderCount'] for row in daily),
                      todayOrderCount=sum(row['orderCount'] for row in daily if row['planDate'] == today),
                      weldCount=sum(row['weldCount'] for row in daily), todayWeldCount=sum(row['weldCount'] for row in daily if row['planDate'] == today),
                      diameterTotal=sum(row['diameterTotal'] for row in daily), rows=daily[:200])
    else:
        _, materials = plan_queries.rows(ctx, 'AntiCorrosionMaterialOrderRow')
        grouped = defaultdict(list)
        active_source_ids = set(source_ids.values())
        for row in materials:
            values = row['values']
            if values.get('source_file') in active_source_ids:
                grouped[(values.get('anti_corrosion_order_no'), values.get('commission_date'))].append(values)
        rows = []
        for (order, day), values in grouped.items():
            seqs = {seq.strip() for value in values for seq in str(value.get('related_library_seqs') or '').replace('，', ',').split(',') if seq.strip()}
            rows.append({'commissionNo': order, 'commissionDate': day, 'weldCount': len(seqs),
                         'totalArea': float(sum((number(value.get('commission_area')) for value in values), Decimal(0))),
                         'segmentCount': 0, 'unitCount': len({value.get('unit') for value in values if value.get('unit')}),
                         'pipelineCount': 0, 'updatedAt': result['updatedAt']})
        result.update(commissionCount=len(rows), weldCount=sum(row['weldCount'] for row in rows),
                      totalArea=sum(row['totalArea'] for row in rows), segmentCount=0, rows=rows[:200], recentPlans=daily[:8])
    return result
