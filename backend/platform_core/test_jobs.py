import csv
import io
import subprocess
import sys
import threading
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import close_old_connections
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from pipecloud.models import Project, BusinessTable, AccessRole, UserProjectRole
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .context import Context
from . import jobs, files
from .job_worker import run_one
from .models import Job, JobAttempt, JobSchedule, StoredFile


def allow(ctx,payload):
    from pipecloud.services.rbac import require_permission
    require_permission(ctx.user,ctx.project,'form.view')


def failing(ctx,payload):
    ctx.checkpoint(30,'处理中')
    raise RuntimeError('暂时不可用')


class DurableJobTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory()
        self.settings=override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.settings.enable()
        self.user=get_user_model().objects.create_user('job_user')
        self.outsider=get_user_model().objects.create_user('job_outsider')
        self.project=Project.objects.create(project_name='任务应用')
        self.other=Project.objects.create(project_name='其他应用')
        self.role=AccessRole.objects.create(name='任务角色',permissions=['form.view','project.view','project.edit'])
        UserProjectRole.objects.create(user=self.user,project=self.project,role=self.role)
        self.ctx=Context(self.user,self.project)
        self.table=forms.save_definition(self.project,{'name':'导出订单','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'quantity','label':'数量','type':'number'}]})
        self.payload={'table_id':self.table.pk}
        self.client.force_login(self.user)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        self.settings.disable();self.directory.cleanup();super().tearDown()

    def seed(self,code='A',quantity='3'):
        return forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':code,'quantity':quantity}})

    def url(self,suffix=''):
        return f'/api/pipecloud/platform/jobs/{suffix}?project_id={self.project.pk}'

    def enqueue(self,**kwargs):
        return jobs.enqueue(self.ctx,'platform.export_csv',self.payload,**kwargs)

    def test_import_history_filters_category_and_preserves_owner_and_application_scope(self):
        own=Job.objects.create(project=self.project,actor=self.user,kind='platform.import_records',payload={},run_after=timezone.now(),title='我的导入')
        Job.objects.create(project=self.project,actor=self.user,kind='platform.export_csv',payload={},run_after=timezone.now(),title='导出')
        Job.objects.create(project=self.project,actor=self.outsider,kind='platform.import_records',payload={},run_after=timezone.now(),title='他人的导入')
        Job.objects.create(project=self.other,actor=self.user,kind='platform.import_records',payload={},run_after=timezone.now(),title='其他应用的导入')
        response=self.client.get(f'/api/pipecloud/platform/jobs/?project_id={self.project.pk}&category=imports')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual([item['id'] for item in response.json()['jobs']],[own.pk])
        self.assertEqual(response.json()['total'],1)

    def test_idempotency_permission_and_atomic_submission(self):
        job=self.enqueue(key='once')
        self.assertEqual(job.pk,self.enqueue(key='once').pk)
        with self.assertRaises(ValidationError):jobs.enqueue(self.ctx,'platform.export_csv',{**self.payload,'query':{'fields':['code']}},key='once')
        with self.assertRaises(PermissionDenied):jobs.enqueue(Context(self.outsider,self.project),'platform.export_csv',self.payload)
        UserProjectRole.objects.create(user=self.user,project=self.other,role=self.role)
        with self.assertRaises(BusinessTable.DoesNotExist):jobs.enqueue(Context(self.user,self.other),'platform.export_csv',self.payload)
        self.assertEqual(Job.objects.count(),1)
        self.assertEqual(job.status,'queued');self.assertIsNone(job.started_at)

    def test_export_csv_runs_in_independent_worker_and_retains_safe_download(self):
        self.seed('=HYPERLINK("bad")');self.seed('B','-2')
        fields=[dict(field) for field in self.table.fields];fields[1]['label']='=SUM(1,2)'
        self.table=forms.save_definition(self.project,{'name':self.table.name,'fields':fields,'revision':self.table.revision},self.table.pk)
        job=self.enqueue()
        self.assertTrue(run_one())
        job.refresh_from_db()
        self.assertEqual(job.status,'succeeded',job.error);self.assertEqual(job.progress,100)
        self.assertEqual(job.result['rows'],2)
        version,stream=files.download(self.ctx,job.result['file_id'])
        with stream: rows=list(csv.reader(io.StringIO(stream.read().decode('utf-8-sig'))))
        self.assertEqual(rows[1][0],"'=HYPERLINK(\"bad\")")
        self.assertEqual(rows[0][1],"'=SUM(1,2)")
        self.assertEqual(rows[2],['B','-2'])
        self.assertEqual(JobAttempt.objects.get(job=job).status,'succeeded')
        # A later file version cannot silently change this completed task's result.
        admin=get_user_model().objects.create_superuser('result_admin','','Test-password-849372')
        files.upload(Context(admin,self.project),SimpleUploadedFile('replacement.csv',b'replacement'),job.result['file_id'],revision=1)
        version,stream=files.download(self.ctx,job.result['file_id'],job.result['file_version'])
        with stream:self.assertIn(b'HYPERLINK',stream.read())

    def test_runtime_permission_revocation_prevents_export(self):
        job=self.enqueue();job=jobs.claim()
        self.role.permissions=[];self.role.save()
        jobs.execute(job.pk,job.lease_token)
        job.refresh_from_db();self.assertEqual(job.status,'failed')
        self.assertFalse(StoredFile.objects.exists())

    def test_export_pages_share_mysql_snapshot_while_records_change(self):
        self.seed('A','1');second=self.seed('B','2')
        self.enqueue();job=jobs.claim()
        from . import job_exports
        original=job_exports.record_batches;errors=[];updated=[False]
        def change():
            try:forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'revision':second.revision,'values':{'code':'B','quantity':'9'}},second.pk)
            except Exception as exc:errors.append(exc)
            finally:close_old_connections()
        def small_pages(ctx,table_id,spec):
            for batch in original(ctx,table_id,spec,size=1):
                yield batch
                if not updated[0]:
                    updated[0]=True;thread=threading.Thread(target=change);thread.start();thread.join(timeout=10)
                    if thread.is_alive():raise RuntimeError('snapshot blocked writer')
        with patch('platform_core.job_exports.record_batches',side_effect=small_pages):jobs.execute(job.pk,job.lease_token)
        self.assertEqual(errors,[]);job.refresh_from_db();self.assertEqual(job.status,'succeeded',job.error)
        version,stream=files.download(self.ctx,job.result['file_id'])
        with stream:rows=list(csv.reader(io.StringIO(stream.read().decode('utf-8-sig'))))
        self.assertEqual(rows[2],['B','2'])
        second.refresh_from_db();self.assertEqual(second.values['quantity'],'9')

    def test_shared_readonly_export_uses_shared_file_access(self):
        from .form_access import set_share
        admin=get_user_model().objects.create_superuser('job_admin','','Test-password-849372')
        UserProjectRole.objects.create(user=self.user,project=self.other,role=self.role)
        set_share(self.project,admin,self.table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        ctx=Context(self.user,self.other)
        job=jobs.enqueue(ctx,'platform.export_csv',self.payload);claimed=jobs.claim()
        jobs.execute(claimed.pk,claimed.lease_token);job.refresh_from_db()
        self.assertEqual(job.status,'succeeded',job.error)
        item=StoredFile.objects.get(pk=job.result['file_id']);self.assertEqual(item.project_id,self.project.pk)
        version,stream=files.download(ctx,item.pk);stream.close()
        set_share(self.project,admin,self.table.pk,{'project_id':self.other.pk,'mode':'none','revision':1})
        with self.assertRaises(BusinessTable.DoesNotExist):files.get(ctx,item.pk)

    def test_disabled_handler_retains_queue_without_execution(self):
        self.enqueue()
        with patch('platform_core.jobs.definitions',return_value={}):self.assertIsNone(jobs.claim())
        self.assertEqual(Job.objects.get().status,'queued')

    def test_worker_spawn_failure_retains_retryable_task(self):
        self.enqueue()
        with patch('platform_core.job_worker.subprocess.Popen',side_effect=OSError('unavailable')):self.assertTrue(run_one())
        self.assertEqual(Job.objects.get().status,'queued')
        self.assertEqual(JobAttempt.objects.get().status,'failed')

    def test_retry_limit_and_attempt_history(self):
        definitions={'test.failing':{'title':'失败测试','handler':'platform_core.test_jobs.failing','authorize':'platform_core.test_jobs.allow','attempts':2}}
        with patch('platform_core.jobs.definitions',return_value=definitions):
            job=jobs.enqueue(self.ctx,'test.failing',{})
            for expected in ('queued','failed'):
                Job.objects.filter(pk=job.pk).update(run_after=timezone.now())
                claimed=jobs.claim();jobs.execute(claimed.pk,claimed.lease_token)
                job.refresh_from_db();self.assertEqual(job.status,expected)
            self.assertEqual(job.history.count(),2)
            retry=jobs.retry(self.ctx,job.pk)
            self.assertNotEqual(retry.pk,job.pk);self.assertEqual(retry.retry_of_id,job.pk)

    def test_cancel_queued_and_recovery_of_abandoned_lease(self):
        first=self.enqueue();jobs.cancel(self.ctx,first.pk)
        self.assertIsNone(jobs.claim())
        job=self.enqueue();claimed=jobs.claim();token=claimed.lease_token
        Job.objects.filter(pk=job.pk).update(lease_until=timezone.now()-timedelta(seconds=1))
        self.assertEqual(jobs.recover(),1)
        with self.assertRaises(jobs.LeaseLost):jobs.JobContext(job.pk,token).checkpoint(20)
        Job.objects.filter(pk=job.pk).update(run_after=timezone.now())
        again=jobs.claim();self.assertNotEqual(token,again.lease_token)
        self.assertEqual(again.attempts,2)
        self.assertEqual(job.history.count(),2)

    def test_expired_atomic_task_write_rolls_back(self):
        self.enqueue();job=jobs.claim()
        real_now=timezone.now;advanced=[False]
        def clock():return real_now()+timedelta(seconds=31 if advanced[0] else 0)
        with patch('platform_core.jobs.timezone.now',side_effect=clock),self.assertRaises(jobs.LeaseLost):
            with jobs.JobContext(job.pk,job.lease_token).atomic():
                Project.objects.create(project_name='不能提交')
                advanced[0]=True
        self.assertFalse(Project.objects.filter(project_name='不能提交').exists())

    def test_active_fenced_batch_renews_before_near_expiry_commit(self):
        self.enqueue();job=jobs.claim();real_now=timezone.now;offset=[29]
        with patch('platform_core.jobs.timezone.now',side_effect=lambda:real_now()+timedelta(seconds=offset[0])):
            with jobs.JobContext(job.pk,job.lease_token).atomic():
                Project.objects.create(project_name='有效续租批次')
                offset[0]=31
        self.assertTrue(Project.objects.filter(project_name='有效续租批次').exists())

    def test_supervisor_kills_real_process_at_deadline(self):
        self.enqueue();Job.objects.update(timeout=1)
        original=subprocess.Popen
        processes=[]
        def slow(*args,**kwargs):
            process=original([sys.executable,'-c','import time; time.sleep(30)'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            processes.append(process);return process
        with patch('platform_core.job_worker.subprocess.Popen',side_effect=slow):self.assertTrue(run_one())
        job=Job.objects.get();self.assertEqual(job.status,'queued');self.assertIn('超时',job.error)
        self.assertIsNotNone(processes[0].poll())

    def test_supervisor_cancels_real_running_process(self):
        self.enqueue();original=subprocess.Popen;started=threading.Event();errors=[]
        def slow(*args,**kwargs):
            process=original([sys.executable,'-c','import time; time.sleep(30)'],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            started.set();return process
        def cancel():
            try:
                if not started.wait(10):raise RuntimeError('worker did not start')
                jobs.cancel(self.ctx,Job.objects.get().pk)
            except Exception as exc:errors.append(exc)
            finally:close_old_connections()
        thread=threading.Thread(target=cancel);thread.start()
        with patch('platform_core.job_worker.subprocess.Popen',side_effect=slow):run_one()
        thread.join(timeout=10)
        self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
        self.assertEqual(Job.objects.get().status,'cancelled')

    def test_concurrent_claims_never_execute_same_job_twice(self):
        job=self.enqueue();barrier=threading.Barrier(2);claims=[];errors=[]
        def claim():
            try:barrier.wait(timeout=5);item=jobs.claim();claims.append(item.pk if item else None)
            except Exception as exc:errors.append(exc)
            finally:close_old_connections()
        threads=[threading.Thread(target=claim) for _ in range(2)]
        for thread in threads:thread.start()
        for thread in threads:thread.join(timeout=10)
        self.assertEqual(errors,[]);self.assertCountEqual(claims,[job.pk,None])
        self.assertEqual(JobAttempt.objects.count(),1)

    def test_schedule_is_persistent_no_overlap_and_permission_loss_pauses(self):
        schedule=jobs.schedule(self.ctx,'platform.export_csv',self.payload,60)
        JobSchedule.objects.filter(pk=schedule.pk).update(next_run=timezone.now()-timedelta(seconds=120))
        self.assertEqual(jobs.dispatch_schedules(),1);self.assertEqual(jobs.dispatch_schedules(),0)
        JobSchedule.objects.filter(pk=schedule.pk).update(next_run=timezone.now()-timedelta(seconds=1))
        self.assertEqual(jobs.dispatch_schedules(),0);self.assertEqual(Job.objects.count(),1)
        self.role.permissions=['form.view'];self.role.save()
        JobSchedule.objects.filter(pk=schedule.pk).update(next_run=timezone.now()-timedelta(seconds=1))
        jobs.dispatch_schedules();schedule.refresh_from_db()
        self.assertFalse(schedule.enabled);self.assertTrue(schedule.error)

    def test_lost_membership_blocks_listing_and_cancellation(self):
        job = self.enqueue()
        UserProjectRole.objects.filter(user=self.user, project=self.project).delete()
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        response = self.client.post(self.url(f'{job.pk}/cancel/'), {}, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        with self.assertRaises(PermissionDenied):
            jobs.cancel(self.ctx, job.pk)
        job.refresh_from_db()
        self.assertEqual(job.status, 'queued')

    def test_revoked_form_pauses_only_its_schedule_and_invalidates_old_revision(self):
        from .form_access import set_share
        admin = get_user_model().objects.create_superuser('scheduler_admin', '', 'Test-password-839263')
        UserProjectRole.objects.create(user=self.user, project=self.other, role=self.role)
        set_share(self.project, admin, self.table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 0})
        invalid = jobs.schedule(Context(self.user, self.other), 'platform.export_csv', self.payload, 60)
        before = invalid.revision
        valid = jobs.schedule(self.ctx, 'platform.export_csv', self.payload, 60)
        set_share(self.project, admin, self.table.pk, {'project_id': self.other.pk, 'mode': 'none', 'revision': 1})
        now = timezone.now()
        JobSchedule.objects.filter(pk=invalid.pk).update(next_run=now-timedelta(seconds=2))
        JobSchedule.objects.filter(pk=valid.pk).update(next_run=now-timedelta(seconds=1))
        self.assertEqual(jobs.dispatch_schedules(), 1)
        invalid.refresh_from_db()
        valid.refresh_from_db()
        self.assertFalse(invalid.enabled)
        self.assertTrue(invalid.error)
        self.assertGreater(invalid.revision, before)
        self.assertEqual(valid.last_job.project_id, self.project.pk)

    def test_deactivated_application_pauses_generic_tasks_until_reenabled(self):
        from .models import ApplicationInstance
        from .registry import Plugin
        plugin = Plugin('example', default_application={'name': '示例', 'entry': '/example'})
        ApplicationInstance.objects.create(project=self.project, plugin_id='example')
        with patch('platform_core.applications.discover', return_value={'example': plugin}), \
             patch('platform_core.applications.validation_registry', return_value=[plugin]):
            job = self.enqueue()
            schedule = jobs.schedule(self.ctx, 'platform.export_csv', self.payload, 60)
            JobSchedule.objects.filter(pk=schedule.pk).update(next_run=timezone.now()-timedelta(seconds=1))
            with patch('platform_core.applications.validation_registry', return_value=[]):
                self.assertEqual(jobs.dispatch_schedules(), 0)
                self.assertIsNone(jobs.claim())
                with self.assertRaises(PermissionDenied):
                    self.enqueue()
            self.assertEqual(jobs.claim().pk, job.pk)
            self.assertEqual(jobs.dispatch_schedules(), 1)

    def test_http_scope_detail_cancel_and_retry(self):
        response=self.client.post(self.url(),{'kind':'platform.export_csv','payload':self.payload},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content);job_id=response.json()['job']['id']
        self.assertEqual(self.client.get(self.url()).json()['total'],1)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.url(f'{job_id}/')).status_code,404)
        self.assertEqual(self.client.post(self.url(f'{job_id}/cancel/'),{},content_type='application/json').status_code,404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(self.url(f'{job_id}/cancel/'),{},content_type='application/json').status_code,200)
        self.assertEqual(self.client.post(self.url(f'{job_id}/retry/'),{},content_type='application/json').status_code,200)
