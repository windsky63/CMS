import json
from datetime import timedelta
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from pipecloud.services.rbac import require_permission
from .pagination import page_number
from .context import Context
from .models import Job, JobSchedule, WorkerHeartbeat
from . import jobs


def endpoint(methods):
    def decorate(fn):
        @wraps(fn)
        @require_http_methods(methods)
        def wrapped(request, **kwargs):
            try:
                ctx=Context.from_request(request,None)
                body=json.loads(request.body or '{}') if request.method!='GET' else {}
                if not isinstance(body,dict): raise ValidationError('请求必须是对象')
                return JsonResponse(fn(request,ctx,body,**kwargs))
            except PermissionDenied as exc: return JsonResponse({'error':str(exc)},status=403)
            except ObjectDoesNotExist: return JsonResponse({'error':'任务不存在或不可访问'},status=404)
            except (ValidationError,ValueError,TypeError) as exc:
                return JsonResponse({'error':'；'.join(exc.messages) if isinstance(exc,ValidationError) else str(exc)},status=400)
        return wrapped
    return decorate


def payload(job):
    return {'id':job.pk,'title':job.title,'kind':job.kind,'status':job.status,'progress':job.progress,
            'message':job.message or ('对应插件已停用，任务暂缓' if job.kind not in jobs.definitions() else ''),'cancel_requested':job.cancel_requested,'attempts':job.attempts,
            'created_at':job.created_at,'run_after':job.run_after,'started_at':job.started_at,'finished_at':job.finished_at,
            'retry_of':job.retry_of_id}


@endpoint(['POST'])
def import_inspect(request,ctx,body):
    from .imports import inspect
    return inspect(ctx,body)


@endpoint(['POST'])
def bulk_start(request,ctx,body,run_id):
    from .bulk_imports import start
    return {'job':payload(start(ctx,run_id))}


@endpoint(['GET','POST'])
def collection(request,ctx,body):
    if request.method=='POST':
        job=jobs.enqueue(ctx,body.get('kind'),body.get('payload',{}),key=body.get('key'),title=body.get('title'))
        return {'job':payload(job)}
    # Task ownership is operational: users see their own jobs in the selected app.
    jobs.require_membership(ctx)
    rows=Job.objects.filter(project=ctx.project,actor=ctx.user).order_by('-id')
    if request.GET.get('category') == 'imports':
        rows=rows.filter(kind__in=['platform.import_records','platform.preflight_import','platform.bulk_import'])
    page=page_number(request.GET.get('page',1));total=rows.count()
    live=WorkerHeartbeat.objects.filter(worker_id__startswith='jobs:',last_seen__gt=timezone.now()-timedelta(seconds=60)).exists()
    return {'jobs':[payload(job) for job in rows[(page-1)*50:page*50]],'total':total,'page':page,'worker_online':live}


@endpoint(['GET'])
def detail(request,ctx,body,job_id):
    job=jobs.owned(ctx,job_id)
    jobs.authorize(ctx,job.kind,job.payload)
    from .models import BulkImport
    run=BulkImport.objects.filter(job=job,project=ctx.project,actor=ctx.user).first()
    attempts = list(job.history.order_by('-id').values('number','status','error','started_at','finished_at'))
    for attempt in attempts:
        attempt['error'] = jobs.public_error(attempt['error'], job.pk)
    return {'job':{**payload(job),'result':job.result,'error':jobs.public_error(job.error, job.pk),'bulk_run':{'id':run.pk,'status':run.status,'completed':run.completed,'total':run.total} if run else None},
            'attempts':attempts}


@endpoint(['POST'])
def cancel(request,ctx,body,job_id):
    return {'job':payload(jobs.cancel(ctx,job_id))}


@endpoint(['POST'])
def retry(request,ctx,body,job_id):
    return {'job':payload(jobs.retry(ctx,job_id))}


def schedule_payload(item):
    return {'id':item.pk,'kind':item.kind,'title':item.title,'payload':item.payload,'interval':item.interval,
            'next_run':item.next_run,'enabled':item.enabled,'revision':item.revision,'last_job':item.last_job_id,'error':jobs.public_error(item.error, item.last_job_id)}


@endpoint(['GET','POST'])
def schedules(request,ctx,body):
    require_permission(ctx.user,ctx.project,'project.edit')
    if request.method=='POST':
        item=jobs.schedule(ctx,body.get('kind'),body.get('payload',{}),body.get('interval'),title=body.get('title'))
        return {'schedule':schedule_payload(item)}
    rows=JobSchedule.objects.filter(project=ctx.project,actor=ctx.user).order_by('-id')[:100]
    return {'schedules':[schedule_payload(item) for item in rows]}


@endpoint(['PATCH','DELETE'])
def schedule_detail(request,ctx,body,schedule_id):
    from django.db import transaction
    require_permission(ctx.user,ctx.project,'project.edit')
    with transaction.atomic():
        item=JobSchedule.objects.select_for_update().get(pk=schedule_id,project=ctx.project,actor=ctx.user)
        if item.revision!=body.get('revision'): raise ValidationError('定时任务已变化')
        if request.method=='DELETE': item.delete(); return {'deleted':True}
        # Enable/pause is intentionally a simple toggle, no JSON editor in the UI.
        if type(body.get('enabled'))is not bool: raise ValidationError('请指定是否启用')
        if body['enabled']: jobs.authorize(ctx,item.kind,item.payload)
        item.enabled=body['enabled'];item.revision+=1;item.error='';item.save()
        return {'schedule':schedule_payload(item)}
