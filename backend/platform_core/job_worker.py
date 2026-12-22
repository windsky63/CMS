"""Supervise an isolated task process so cancellation and deadlines can stop it."""
import os
import subprocess
import sys
import time
from datetime import timedelta
from django.conf import settings
from django.db import connection, close_old_connections
from django.utils import timezone
from . import jobs
from .models import Job


def run_one(worker_id=None):
    from .registry import installed
    if any(plugin.id=='approval' for plugin in installed()):
        from plugins.approval.api import process_timeouts
        process_timeouts()
    jobs.recover(); jobs.dispatch_schedules()
    job=jobs.claim()
    if not job: return False
    env={**os.environ, 'MYSQL_DATABASE':connection.settings_dict['NAME'],
         'ERP_PRIVATE_MEDIA_ROOT':str(settings.PRIVATE_MEDIA_ROOT), 'ERP_MAX_FILE_SIZE':str(settings.ERP_MAX_FILE_SIZE)}
    try:
        process=subprocess.Popen([sys.executable,str(settings.BASE_DIR/'manage.py'),'execute_job',str(job.pk),job.lease_token],
            env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except OSError:
        from django.db import transaction
        with transaction.atomic():
            current=Job.objects.select_for_update().get(pk=job.pk)
            if current.status=='running' and current.lease_token==job.lease_token: jobs._fail(current,'无法启动工作进程')
        return True
    error=None
    try:
        while process.poll() is None:
            close_old_connections()
            if worker_id:
                from .models import WorkerHeartbeat
                WorkerHeartbeat.objects.filter(worker_id=worker_id).update(last_seen=timezone.now())
            current=Job.objects.get(pk=job.pk)
            if current.status!='running' or current.lease_token!=job.lease_token: break
            if current.cancel_requested: error=jobs.Cancelled(); break
            if job.started_at+timedelta(seconds=job.timeout)<=timezone.now(): error=jobs.TimedOut(); break
            if jobs.renew(job.pk,job.lease_token) is False: error=jobs.LeaseLost(); break
            time.sleep(0.5)
    finally:
        if process.poll() is None:
            process.terminate()
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
    # A killed subprocess loses any uncommitted database writes. Committed steps
    # must be idempotent; the CSV handler commits output only with success.
    if Job.objects.filter(pk=job.pk,status='running',lease_token=job.lease_token).exists():
        from django.db import transaction
        with transaction.atomic():
            current=Job.objects.select_for_update().get(pk=job.pk)
            if current.status=='running' and current.lease_token==job.lease_token:
                jobs._fail(current,'任务已取消' if isinstance(error,jobs.Cancelled) else '任务执行超时' if isinstance(error,jobs.TimedOut) else '工作进程异常退出',cancelled=current.cancel_requested)
    return True
