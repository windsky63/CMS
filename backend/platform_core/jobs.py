"""Durable application jobs. MySQL leases fence stale workers and atomic writes."""
from platform_core.role_access import permission_read
import json
import re
import uuid
from contextlib import contextmanager
from datetime import timedelta
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.module_loading import import_string
from pipecloud.models import Project
from pipecloud.services.rbac import permissions_for, require_permission
from .applications import application_plugin, visible_applications
from .context import Context
from .models import Job, JobAttempt, JobSchedule
from .registry import installed

LEASE_SECONDS = 30
TERMINAL = {'succeeded', 'failed', 'cancelled'}


class Cancelled(Exception): pass
class LeaseLost(Exception): pass
class TimedOut(Exception): pass


def definitions():
    result = {'platform.export_csv': {'handler': 'platform_core.job_exports.export_csv',
        'authorize': 'platform_core.job_exports.authorize', 'title': '导出表单 CSV', 'timeout': 600, 'attempts': 3}}
    for plugin in installed(): result.update(plugin.job_handlers)
    result['platform.export_xlsx']={**result['platform.export_csv'],'handler':'platform_core.job_exports.export_xlsx','title':'导出表单 XLSX'}
    result['platform.import_records']={'handler':'platform_core.imports.execute','authorize':'platform_core.imports.authorize','title':'导入表单记录','timeout':600,'attempts':1}
    result['platform.schema_upgrade']={'handler':'platform_core.schema_upgrade.execute_job','authorize':'platform_core.schema_upgrade.authorize_job','title':'分批结构回填','timeout':3600,'attempts':1}
    result['platform.empty_trash']={'handler':'platform_core.trash_jobs.execute','authorize':'platform_core.trash_jobs.authorize','title':'清空并关闭表单回收站','timeout':1800,'attempts':1}
    result['platform.boolean_upgrade']={'handler':'platform_core.boolean_upgrade.execute_job','authorize':'platform_core.boolean_upgrade.authorize_job','title':'原地升级布尔状态字段','timeout':3600,'attempts':1}
    for kind,handler,title in [('preflight_import','preflight','批量导入预检'),('bulk_import','execute','分批导入记录')]:
        result['platform.'+kind]={'handler':'platform_core.bulk_imports.'+handler,'authorize':'platform_core.bulk_imports.authorize','title':title,'timeout':3600,'attempts':1}
    return result


def authorize(ctx, kind, payload):
    if not ctx.user or not ctx.user.is_authenticated or not ctx.user.is_active: raise PermissionDenied('请先登录')
    application_plugin(ctx.project)
    spec = definitions().get(kind)
    if not spec: raise ValidationError('任务类型未启用')
    import_string(spec['authorize'])(ctx, payload)
    return spec


def bounded(value):
    if not isinstance(value, dict): raise ValidationError('任务参数和结果必须是对象')
    if len(json.dumps(value, ensure_ascii=False, allow_nan=False).encode()) > 65536: raise ValidationError('任务参数或结果过大，请使用文件传递')
    return value


@transaction.atomic
def enqueue(ctx, kind, payload, *, title=None, key=None, run_after=None, retry_of=None):
    payload = bounded(payload)
    spec = authorize(ctx, kind, payload)
    title = title or spec['title']
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 160: raise ValidationError('任务名称无效')
    if key is not None and (not isinstance(key, str) or not 1 <= len(key) <= 160): raise ValidationError('幂等标识无效')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    if key:
        previous = Job.objects.filter(project=ctx.project, actor=ctx.user, kind=kind, key=key).first()
        if previous:
            if previous.payload != payload: raise ValidationError('幂等标识已用于其他参数')
            return previous
    return Job.objects.create(project=ctx.project, actor=ctx.user, kind=kind, payload=payload,
        title=title.strip(), key=key, max_attempts=spec.get('attempts',3), timeout=spec.get('timeout',600),
        run_after=run_after or timezone.now(), retry_of=retry_of)


def require_membership(ctx):
    application_plugin(ctx.project)
    if not permissions_for(ctx.user, ctx.project):
        raise PermissionDenied('没有此应用的任务访问权限')


def owned(ctx, job_id):
    filters = {'pk': job_id, 'project': ctx.project}
    if not ctx.user.is_superuser:
        filters['actor'] = ctx.user
    job = Job.objects.get(**filters)
    require_membership(ctx)
    return job


@transaction.atomic
def cancel(ctx, job_id):
    job = owned(ctx, job_id)
    job = Job.objects.select_for_update().get(pk=job.pk)
    if job.status in TERMINAL: raise ValidationError('任务已结束')
    job.cancel_requested = True
    if job.status == 'queued': job.status='cancelled'; job.finished_at=timezone.now()
    job.save(update_fields=['status','cancel_requested','finished_at'])
    if job.status=='cancelled':
        from .events import publish
        publish('job.cancelled', job_id=job.pk, project_id=job.project_id, actor_id=job.actor_id)
    return job


def retry(ctx, job_id):
    job = owned(ctx, job_id)
    if job.status not in {'failed','cancelled'}: raise ValidationError('只允许重试已失败或已取消的任务')
    if job.kind=='platform.bulk_import':
        from .bulk_imports import start
        return start(ctx,job.payload['run_id'])
    if job.kind=='platform.preflight_import':
        from .bulk_imports import retry_preflight
        return retry_preflight(ctx,job.payload['run_id'])
    if job.kind=='platform.schema_upgrade':
        from .schema_upgrade import enqueue as enqueue_upgrade
        from .data import DataContext
        return enqueue_upgrade(DataContext(ctx.user,ctx.project),job.payload['table_id'],job.payload['plan_id'])
    return enqueue(ctx, job.kind, job.payload, title=job.title, retry_of=job)


def public_error(message, job_id=None):
    """Keep exception details in the worker log and database, out of client payloads."""
    if not message:
        return ''
    if re.search(r'^[\w.]+(?:Error|Exception|Denied|DoesNotExist):|Traceback|SQLSTATE|\bSELECT\b.+\bFROM\b|[a-z]:[\\/]|/(?:home|usr|var|tmp|opt)/|erp://', message, re.I):
        ref = f'（任务 #{job_id}）' if job_id else ''
        return f'任务处理异常{ref}，请联系管理员核查'
    return message


def _attempt(job, status, error=''):
    JobAttempt.objects.filter(job=job, token=job.lease_token).update(status=status, error=error, finished_at=timezone.now())


def _fail(job, error, *, permanent=False, cancelled=False):
    _attempt(job, 'cancelled' if cancelled else 'failed', error)
    job.status = 'cancelled' if cancelled else 'failed' if permanent or job.attempts >= job.max_attempts else 'queued'
    job.error=error; job.message=''; job.lease_token=''; job.lease_until=None
    job.finished_at=timezone.now() if job.status in TERMINAL else None
    if job.status=='queued': job.run_after=timezone.now()+timedelta(seconds=min(300, 2**job.attempts))
    job.save()
    if job.status in TERMINAL:
        from .events import publish
        publish('job.'+job.status, job_id=job.pk, project_id=job.project_id, actor_id=job.actor_id)


@transaction.atomic
def recover():
    jobs = Job.objects.select_for_update(skip_locked=True).filter(status='running', lease_until__lt=timezone.now())
    count = 0
    for job in jobs[:100]:
        _fail(job, '工作进程中断或租约过期', cancelled=job.cancel_requested)
        count += 1
    return count


@transaction.atomic
def claim():
    job = Job.objects.select_for_update(skip_locked=True).filter(
        status='queued', run_after__lte=timezone.now(), kind__in=definitions(),
        project__in=visible_applications(Project.objects.all()),
    ).order_by('run_after', 'id').first()
    if not job: return None
    job.attempts+=1; job.status='running'; job.progress=0; job.message=''; job.error=''
    job.started_at=timezone.now(); job.finished_at=None
    job.lease_token=uuid.uuid4().hex; job.lease_until=timezone.now()+timedelta(seconds=LEASE_SECONDS)
    job.save()
    JobAttempt.objects.create(job=job, number=job.attempts, token=job.lease_token)
    return job


@transaction.atomic
def renew(job_id, token):
    job=Job.objects.select_for_update(skip_locked=True).filter(pk=job_id).first()
    if not job: return None  # A short atomic business write currently owns the lock.
    if job.lease_token!=token or job.status!='running' or job.lease_until<=timezone.now(): return False
    job.lease_until=timezone.now()+timedelta(seconds=LEASE_SECONDS); job.save(update_fields=['lease_until'])
    return True


class JobContext:
    def __init__(self, job_id, token):
        self.job_id=job_id; self.token=token

    def check(self, locked=False):
        query = Job.objects.select_for_update() if locked else Job.objects
        job = query.get(pk=self.job_id)
        if job.status!='running' or job.lease_token!=self.token or not job.lease_until or job.lease_until<=timezone.now(): raise LeaseLost()
        if job.cancel_requested: raise Cancelled()
        if job.started_at+timedelta(seconds=job.timeout)<=timezone.now(): raise TimedOut()
        ctx = Context(job.actor, job.project)
        authorize(ctx, job.kind, job.payload)
        self.context=ctx
        return job

    @contextmanager
    def atomic(self):
        with transaction.atomic():
            job=self.check(locked=True)
            # A busy sequence of short write batches can starve the supervisor's
            # SKIP LOCKED renewal. Renew under the already validated fencing token.
            # Large atomic cleanups hold the job row, so the external lease renewer cannot acquire it.
            duration = job.timeout if job.kind in ('platform.empty_trash','platform.schema_upgrade') else LEASE_SECONDS
            job.lease_until=timezone.now()+timedelta(seconds=duration)
            job.save(update_fields=['lease_until'])
            expires=job.lease_until
            yield job
            # No stale worker may commit effects after its deadline or cancellation.
            if expires<=timezone.now(): raise LeaseLost()
            if job.started_at+timedelta(seconds=job.timeout)<=timezone.now(): raise TimedOut()

    def checkpoint(self, progress, message=''):
        if type(progress)is not int or not 0<=progress<=99: raise ValidationError('任务进度须为 0 至 99')
        with self.atomic() as job:
            job.progress=progress; job.message=str(message)[:240]; job.save(update_fields=['progress','message'])

    def complete(self, result):
        with self.atomic() as job:
            job.result=bounded(result); job.status='succeeded'; job.progress=100; job.message='已完成'; job.finished_at=timezone.now()
            _attempt(job, 'succeeded')
            job.lease_token=''; job.lease_until=None; job.save()
            from .events import publish
            publish('job.succeeded', job_id=job.pk, project_id=job.project_id, actor_id=job.actor_id)


def execute(job_id, token):
    context=JobContext(job_id,token)
    try:
        job=context.check()
        result=import_string(definitions()[job.kind]['handler'])(context, job.payload)
        if Job.objects.filter(pk=job_id, status='running', lease_token=token).exists(): context.complete(result or {})
    except LeaseLost: return
    except Exception as exc:
        with transaction.atomic():
            job=Job.objects.select_for_update().get(pk=job_id)
            if job.lease_token!=token or job.status!='running': return
            message='任务已取消' if isinstance(exc,Cancelled) else '任务执行超时' if isinstance(exc,TimedOut) else '；'.join(exc.messages) if isinstance(exc,ValidationError) else f'{type(exc).__name__}: {str(exc)[:1000]}'
            _fail(job, message, permanent=isinstance(exc,(ValidationError,PermissionDenied,ObjectDoesNotExist)), cancelled=isinstance(exc,Cancelled) or job.cancel_requested)


@transaction.atomic
def schedule(ctx, kind, payload, interval, *, title=None, schedule_id=None, revision=None, enabled=True):
    with permission_read():
        require_permission(ctx.user,ctx.project,'project.edit')
        spec=authorize(ctx,kind,bounded(payload))
    if type(interval)is not int or not 60<=interval<=31536000 or type(enabled)is not bool: raise ValidationError('定时间隔须为 60 秒至 365 天')
    title=title or spec['title']
    if not isinstance(title,str) or not 1<=len(title)<=160: raise ValidationError('任务名称无效')
    if schedule_id:
        item=JobSchedule.objects.select_for_update().get(pk=schedule_id, project=ctx.project, actor=ctx.user)
        if item.revision!=revision: raise ValidationError('定时任务已变化')
        item.kind=kind; item.payload=payload; item.interval=interval; item.title=title; item.enabled=enabled
        item.revision+=1; item.error=''; item.next_run=timezone.now()+timedelta(seconds=interval); item.save()
    else: item=JobSchedule.objects.create(project=ctx.project,actor=ctx.user,kind=kind,payload=payload,interval=interval,title=title,enabled=enabled,next_run=timezone.now()+timedelta(seconds=interval))
    return item


def dispatch_schedules():
    count=0
    ids = JobSchedule.objects.filter(
        enabled=True, next_run__lte=timezone.now(), kind__in=definitions(),
        project__in=visible_applications(Project.objects.all()),
    ).order_by('next_run', 'id').values_list('id', flat=True)[:100]
    for pk in list(ids):
        with transaction.atomic():
            item=JobSchedule.objects.select_for_update(skip_locked=True).filter(pk=pk,enabled=True,next_run__lte=timezone.now()).first()
            if not item: continue
            due=item.next_run
            item.next_run+=timedelta(seconds=(int((timezone.now()-due).total_seconds()//item.interval)+1)*item.interval)
            try:
                ctx=Context(item.actor,item.project)
                with permission_read():
                    require_permission(ctx.user,ctx.project,'project.edit')
                    authorize(ctx,item.kind,item.payload)
                if not item.last_job_id or item.last_job.status in TERMINAL:
                    item.last_job=enqueue(ctx,item.kind,item.payload,title=item.title,key=f'schedule:{item.pk}:{due.isoformat()}'); count+=1
            except (PermissionDenied, ValidationError, ObjectDoesNotExist) as exc:
                item.enabled = False
                item.revision += 1
                item.error = '任务依赖的资源不存在或授权已撤销' if isinstance(exc, ObjectDoesNotExist) else str(exc)[:1000]
            item.save()
    return count
