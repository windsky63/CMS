import os
import subprocess
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, AccessRole, UserProjectRole, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .job_worker import run_one
from .models import Job, JobSchedule


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class ImportBrowserTests(LiveServerTestCase):
    def test_real_import_preflight_and_completion(self):
        self.run_import(False)

    def test_real_bulk_preflight_confirmation_and_completion(self):
        self.run_import(True)

    def test_invalid_import_preview_and_mapping_do_not_write_records(self):
        self.run_import(False,errors_only=True)

    def run_import(self,bulk,errors_only=False):
        with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_user('task_browser',password='Browser-test-password-1029')
            app=Project.objects.create(project_name='任务浏览器验收')
            role=AccessRole.objects.create(name='导出角色',permissions=['project.view','project.edit','form.view','form.record.create'])
            UserProjectRole.objects.create(user=user,project=app,role=role)
            table=forms.save_definition(app,{'name':'浏览器订单','fields':[{'key':'code','label':'编号','type':'text','unique':True,'required':True}]})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            if bulk:env['ERP_TEST_BULK']='1'
            if errors_only:env['ERP_TEST_IMPORT_ERRORS']='1'
            stop=threading.Event();errors=[]
            def worker():
                try:
                    while not stop.wait(0.2):run_one()
                except Exception as exc:errors.append(exc)
                finally:close_old_connections()
            thread=threading.Thread(target=worker);thread.start()
            script=Path(__file__).resolve().parents[2]/'frontend/tests/imports.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertFalse(Job.objects.filter(project=app).exclude(status='succeeded').exists())
                self.assertEqual(Job.objects.filter(project=app).count(),0 if errors_only else 2 if bulk else 1)
                self.assertEqual(table.rows.count(),0 if errors_only else 201 if bulk else 1)
                if not bulk and not errors_only:self.assertEqual(table.rows.get().values['code'],'IMPORTED-001')
            finally:
                stop.set();thread.join(timeout=15)
                self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
                for table in BusinessTable.objects.all():storage.drop_table(table)
