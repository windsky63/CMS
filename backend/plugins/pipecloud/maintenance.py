"""Application maintenance uses the public scheduler; no legacy scheduler process."""
from platform_core.role_access import permission_read
from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from pipecloud.models import Project
from pipecloud.services.rbac import require_permission
from platform_core import jobs
from platform_core.models import JobSchedule

from . import plan_execution, plan_queries, plan_rollover


def authorize(ctx, payload):
    if payload != {}:
        raise ValidationError('自动维护任务不接受自定义执行参数')
    plan_rollover.authorize(ctx, {'planKey': 'cutting'})


@transaction.atomic
def configuration(ctx, body=None):
    with permission_read():
        for code in ('project.edit', 'pipecloud.configure'):
            require_permission(ctx.user, ctx.project, code)
        authorize(ctx, {})
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    item = JobSchedule.objects.filter(project=ctx.project, kind='pipecloud.maintenance').order_by('pk').first()
    if body is not None:
        if not isinstance(body, dict) or set(body) != {'enabled'} or type(body['enabled']) is not bool:
            raise ValidationError('请选择是否开启自动维护')
        if item and item.actor_id != ctx.user.pk:
            raise PermissionDenied('自动维护由另一位应用管理员创建，请由创建者在任务中心调整')
        if not item and body['enabled']:
            item = jobs.schedule(ctx, 'pipecloud.maintenance', {}, 3600, title='PipeCloud 每日完成同步与计划滚动')
        elif item and item.enabled != body['enabled']:
            item.enabled = body['enabled']; item.revision += 1; item.save(update_fields=['enabled', 'revision'])
    return {'enabled': bool(item and item.enabled), 'scheduleId': item.pk if item else None,
            'canEdit': not item or item.actor_id == ctx.user.pk, 'nextRun': item.next_run if item else None,
            'error': item.error if item else ''}


def execute(job, payload):
    ctx = job.context
    authorize(ctx, payload)
    day = (timezone.localdate() - timedelta(days=1)).strftime('%Y%m%d')
    job.checkpoint(5, '同步前一业务日完成情况并协调后续排产')
    with job.atomic():
        Project.objects.select_for_update().get(pk=ctx.project.pk)
        runs, records = plan_queries.rows(ctx, 'ScheduledTaskRun')
        already = next((row for row in records if row['values'].get('task_name') == 'daily_maintenance'
                        and row['values'].get('business_date') == plan_rollover.parse_day(day).isoformat()), None)
        if already and already['values'].get('status') == 'succeeded':
            job.complete({**already['values']['stats'], 'alreadyExecuted': True})
            return {}
        _, plans = plan_queries.rows(ctx, 'PlanRecord')
        for plan in plans:
            key = plan['values'].get('plan_key')
            if key not in plan_execution.PRIMARY_FILES or plan_queries.date_text(plan['values']['plan_date']) != day:
                continue
            primary = next((file for file in plan['values'].get('files', []) if file['name'] == plan_execution.PRIMARY_FILES[key]), None)
            if not primary:
                raise ValidationError('前一业务日计划缺少主单，自动维护已停止')
            for sheet in primary['sheets']:
                params = {'planFolder': plan['values']['plan_folder'], 'file': primary['name'], 'sheet': sheet}
                data = plan_queries.file_payload(ctx, key, params)
                plan_execution.save_file(ctx, key, params, data, business_day=day)
        cutting = plan_rollover.run(job, {'planKey': 'cutting', 'businessDate': day})
        welding = plan_rollover.run(job, {'planKey': 'welding', 'businessDate': day})
        result = {'businessDate': day, 'cutting': cutting, 'welding': welding}
        runs.save({'task_name': 'daily_maintenance', 'business_date': plan_rollover.parse_day(day).isoformat(),
                   'status': 'succeeded', 'stats': result, 'finished_at': timezone.now().isoformat()},
                  schema_revision=runs.table.revision, source='pipecloud.maintenance')
        job.complete(result)
    return {}
