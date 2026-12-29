"""Capacity-limited rollover with atomic cascading of unstarted downstream welding."""
from datetime import datetime, timedelta
from decimal import Decimal
import hashlib
import json
from types import SimpleNamespace

import pandas as pd
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils import timezone
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import files, record_lifecycle
from platform_core.form_access import resolve
from platform_core.record_context import mutation

from . import form_frames, plan_changes, plan_queries as query, plan_algorithms as algorithms
from .plan_execution import authorize as execution_permissions, STATUS_FIELDS, PRIMARY_FILES, number, save
from .services import Repository, role_spec

ROLES = ('ScheduledTaskRun', 'WeldRolloverLog', 'DataSourceFile')


def authorize(ctx, payload):
    execution_permissions(ctx)
    require_permission(ctx.user, ctx.project, 'form.record.delete')
    if not isinstance(payload, dict) or set(payload) - {'planKey', 'businessDate'} or payload.get('planKey') not in ('cutting', 'welding'):
        raise ValidationError('滚动任务参数无效')
    if payload.get('businessDate'):
        day = query.date_text(payload['businessDate'])
        if day > timezone.localdate().strftime('%Y%m%d'):
            raise ValidationError('不能提前滚动未来业务日')
    for role in ROLES:
        resolve(ctx.project, Repository(ctx.project, ctx.user, role).table.pk, write=True)


def policy(ctx):
    _, records = query.rows(ctx, 'ProjectSchedulePolicy')
    if len(records) > 1:
        raise ValidationError('应用存在多份排产策略，请先核对')
    return records[0]['values'] if records else {}


def parse_day(value):
    return datetime.strptime(query.date_text(value), '%Y%m%d').date()


def eligible(day, settings):
    schedule = algorithms.future_schedule
    return schedule._next_schedule_date(day, skip_holidays=settings.get('skip_holidays', True),
        holiday_dates=set(schedule._split_date_list(settings.get('holiday_dates'))),
        canceled_weekend_dates=set(schedule._split_date_list(settings.get('canceled_weekend_dates'))))


def collect(ctx, key, business_day, cuts, settings, *, cascade=False):
    _, plans = query.rows(ctx, 'PlanRecord')
    _, masters = query.rows(ctx, 'MasterScheduleRow')
    by_seq = {row['values']['library_seq']: row['values'] for row in masters}
    target_plans = [row for row in plans if row['values'].get('plan_key') == key
                    and query.date_text(row['values']['plan_date']) >= business_day]
    candidates, future, seen = [], [], set()
    for plan in sorted(target_plans, key=lambda row: row['values']['plan_date']):
        day = query.date_text(plan['values']['plan_date'])
        source_repo, sources, groups = plan_changes.related_rows(ctx, plan)
        if day > business_day:
            # A future plan containing construction records cannot be rebuilt.
            plan_changes.check_unfinished(ctx, key, groups)
            future.append((plan, source_repo, sources, groups))
        primary = next((file for file in plan['values']['files'] if file['name'] == PRIMARY_FILES[key]), None)
        if primary is None:
            raise ValidationError('计划缺少主单，不能自动滚动')
        source_key = next(row['values']['record_key'] for row in sources if row['values']['source_key'] == primary['sourceKey'])
        repo, records = groups[0]
        labels = {field['key']: field['label'] for field in role_spec(repo.role)['fields'] if field['key'] not in query.INTERNAL}
        for row in records:
            values = row['values']; seq = str(values.get('library_seq') or '')
            if values.get('source_file') != source_key or values.get(STATUS_FIELDS[key]) is True:
                continue
            if not seq or seq in seen:
                raise ValidationError('滚动计划含重复或缺失库序号，请先核对')
            master = by_seq.get(seq)
            if not master:
                raise ValidationError('滚动计划缺少总计划关联')
            if master.get(STATUS_FIELDS[key]) is True:
                continue
            if key == 'cutting' and master.get('completed_flag') is True:
                raise ValidationError('未完成下料的焊口已有焊接完成记录，请核对后再滚动')
            current_date = master.get(plan_changes.DATE_FIELDS[key])
            if current_date and query.date_text(current_date) != day:
                # Historical carry rows remain visible but do not become fresh work again.
                continue
            if cascade and day == business_day and seq not in cuts:
                continue
            ready = parse_day(day) + (timedelta(days=1) if day == business_day else timedelta())
            if key == 'welding':
                cut = cuts.get(seq) or master.get('cut_date')
                if cut and cut != '/':
                    ready = max(ready, parse_day(cut) + timedelta(days=max(1, int(settings.get('cutting_lead_days') or 1))))
            frame_row = {label: values.get(field) for field, label in labels.items()}
            candidates.append({'seq': seq, 'from': day, 'ready': ready, 'row': frame_row,
                               'diameter': number(values.get('diameter')), 'master': master})
            seen.add(seq)
    return candidates, future


def pack(candidates, settings):
    target = number(settings.get('target_diameter') or 260)
    maximum = number(settings.get('rollover_max_diameter') or 300)
    order_limit = int(settings.get('orders_per_day') or 3)
    if target <= 0 or maximum < target or not 1 <= order_limit <= 100:
        raise ValidationError('滚动产能参数无效')
    if any(item['diameter'] <= 0 or item['diameter'] > maximum for item in candidates):
        raise ValidationError('焊口寸径无效或超过单单产能上限，未调整计划')
    queue = list(candidates)
    days = {}
    if not queue:
        return days
    day = eligible(min(item['ready'] for item in queue), settings)
    for _ in range(366):
        sheets = []
        for _ in range(order_limit):
            selected, total = [], Decimal(0)
            for item in queue:
                if item['ready'] > day or total + item['diameter'] > maximum:
                    continue
                selected.append(item); total += item['diameter']
                if total >= target:
                    break
            if not selected:
                break
            sheets.append(selected)
            chosen = {item['seq'] for item in selected}
            queue = [item for item in queue if item['seq'] not in chosen]
        if sheets:
            days[day.strftime('%Y%m%d')] = sheets
        if not queue:
            return days
        day = eligible(day + timedelta(days=1), settings)
    raise ValidationError('滚动超过 366 个计划日，未调整计划')


def outputs(key, packed):
    result = []
    for day, sheets in packed.items():
        frames = {}
        for index, selected in enumerate(sheets, 1):
            frame = pd.DataFrame([item['row'] for item in selected])
            if key == 'cutting':
                frame = algorithms._build_cutting_plan_for_sheet(str(index), frame, parse_day(day))
            else:
                frame = algorithms.future_schedule._build_welding_plan_for_sheet(str(index), frame,
                    parse_day(day) - timedelta(days=1), parse_day(day))
                for row_index, item in enumerate(selected):
                    frame.at[row_index, '下料日期'] = item['master'].get('cut_date') or ''
                    frame.at[row_index, '下料排产单号'] = item['master'].get('cut_order_no') or ''
            frames[str(index)] = {'columns': list(frame.columns), 'rows': json.loads(frame.to_json(orient='records'))}
        result.append({'plan_key': key, 'plan_date': day, 'file_name': PRIMARY_FILES[key], 'sheets': frames, 'record': True})
    return result


def retire(ctx, future):
    for plan, source_repo, sources, groups in future:
        for source in sources:
            save(source_repo, source, {'source_type': 'rolled-plan', 'source_key': f'rolled:{source["id"]}:{source["values"]["source_key"]}'}, source='pipecloud.compute')
        plan_repo = Repository(ctx.project, ctx.user, 'PlanRecord')
        for repo, records in (*groups, (plan_repo, [plan])):
            for row in records:
                with mutation(ctx.user, ctx.project, source='pipecloud.execution'):
                    record_lifecycle.delete(ctx.project, ctx.user, repo.table.pk, row['id'], row['revision'])


def run(job, payload):
    ctx = job.context
    authorize(ctx, payload)
    business_day = query.date_text(payload.get('businessDate') or timezone.localdate().strftime('%Y%m%d'))
    key = payload['planKey']; task_name = f'rollover_incomplete_{key}_plan'
    job.checkpoint(5, '检查工序关联和排产产能')
    from .write_preparation import prepared_business_writes
    with job.atomic(), prepared_business_writes(ctx):
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        runs, records = query.rows(ctx, 'ScheduledTaskRun')
        previous = next((row for row in records if row['values'].get('task_name') == task_name
                         and row['values'].get('business_date') == parse_day(business_day).isoformat()), None)
        if previous and previous['values'].get('status') == 'succeeded':
            return {**previous['values']['stats'], 'alreadyExecuted': True}
        settings = policy(ctx)
        if not settings.get('auto_rollover_enabled', True):
            return {'skipped': True, 'reason': '应用未启用自动滚动'}
        candidates, future = collect(ctx, key, business_day, {}, settings)
        if not any(item['from'] == business_day for item in candidates):
            return {'moveCount': 0, 'businessDate': business_day, 'hasTodayPlan': False}
        packed = pack(candidates, settings)
        cuts = {item['seq']: day for day, sheets in packed.items() for sheet in sheets for item in sheet} if key == 'cutting' else {}
        all_outputs = outputs(key, packed)
        cut_orders = {row['库序号']: row.get('下料排产单号') for output in all_outputs if output['plan_key'] == 'cutting'
                      for sheet in output['sheets'].values() for row in sheet['rows']}
        moved = [(key, item, day) for day, sheets in packed.items() for sheet in sheets for item in sheet if day != item['from']]
        if key == 'cutting':
            weld_candidates, weld_future = collect(ctx, 'welding', business_day, cuts, settings, cascade=True)
            weld_packed = pack(weld_candidates, settings)
            # Carry the freshly assigned cutting dates into welding output and master rows.
            for item in weld_candidates:
                if item['seq'] in cuts:
                    item['master'] = {**item['master'], 'cut_date': cuts[item['seq']], 'cut_order_no': cut_orders[item['seq']]}
            all_outputs.extend(outputs('welding', weld_packed))
            moved.extend(('welding', item, day) for day, sheets in weld_packed.items() for sheet in sheets for item in sheet if day != item['from'])
            future.extend(weld_future)
        assignments = {(output['plan_key'], str(row.get('库序号'))): output['plan_date'] for output in all_outputs
                       for sheet in output['sheets'].values() for row in sheet['rows']}
        for stage_key, candidate, target_day in moved:
            updated_master = {**candidate['master'], **{plan_changes.DATE_FIELDS[stage]: day
                for (stage, seq), day in assignments.items() if seq == candidate['seq']}}
            plan_changes.validate_dates(ctx, stage_key, [{'values': updated_master}], target_day)
        retire(ctx, future)
        for index, output in enumerate(all_outputs):
            output['id'] = str(index)
        source_repo = Repository(ctx.project, ctx.user, 'DataSourceFile')
        archive = files.generate(ctx, ContentFile(json.dumps(all_outputs, ensure_ascii=False).encode(), name=f'pipecloud-rollover-{job.job_id}.json'), source_repo.table.pk)
        from .plan_storage import save_outputs
        with form_frames.session(ctx, action='plan_rollover'):
            save_outputs(ctx, all_outputs, SimpleNamespace(file_id=archive['id']))
        master_repo, masters = query.rows(ctx, 'MasterScheduleRow')
        for row in masters:
            start_stage = row['values'].get('production_start_stage')
            start_day = assignments.get((start_stage, str(row['values'].get('library_seq'))))
            if start_day and row['values'].get('production_start_date') != start_day:
                save(master_repo, row, {'production_start_date': start_day})
        result = {'businessDate': business_day, 'planKey': key, 'moveCount': len(moved),
                  'affectedPlanDates': sorted({output['plan_date'] for output in all_outputs})}
        saved = runs.save({'task_name': task_name, 'business_date': parse_day(business_day).isoformat(), 'status': 'succeeded',
                           'stats': result, 'finished_at': timezone.now().isoformat()},
                          row_id=previous['id'] if previous else None, revision=previous['revision'] if previous else None,
                          schema_revision=runs.table.revision, source='pipecloud.rollover')
        logs = Repository(ctx.project, ctx.user, 'WeldRolloverLog')
        for stage_key, item, day in moved:
            identity = f'{stage_key}:{item["seq"]}'
            logs.save({'task_run': runs.values(saved)['record_key'], 'weld_key': identity,
                       'weld_key_hash': hashlib.sha256(identity.encode()).hexdigest(), 'from_date': parse_day(item['from']).isoformat(),
                       'to_date': parse_day(day).isoformat(), 'diameter': float(item['diameter'])}, schema_revision=logs.table.revision, source='pipecloud.rollover')
        return result


def execute(job, payload):
    with job.atomic():
        job.complete(run(job, payload))
    return {}
