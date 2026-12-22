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
class TaskCenterBrowserTests(LiveServerTestCase):
    def test_real_export_download_and_schedule_controls(self):
        with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_user('task_browser',password='Browser-test-password-1029')
            app=Project.objects.create(project_name='任务浏览器验收')
            role=AccessRole.objects.create(name='导出角色',permissions=['project.view','project.edit','form.view'])
            UserProjectRole.objects.create(user=user,project=app,role=role)
            table=forms.save_definition(app,{'name':'浏览器订单','fields':[{'key':'code','label':'编号','type':'text','unique':True,'required':True}]})
            forms.save_row(app,table.pk,{'schemaRevision':1,'values':{'code':'REAL-EXPORT-001'}})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            stop=threading.Event();errors=[]
            def worker():
                try:
                    while not stop.wait(0.2):run_one()
                except Exception as exc:errors.append(exc)
                finally:close_old_connections()
            thread=threading.Thread(target=worker);thread.start()
            script=Path(__file__).resolve().parents[2]/'frontend/tests/jobs.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(Job.objects.get(project=app).status,'succeeded')
                self.assertEqual(JobSchedule.objects.filter(project=app).count(),0)
            finally:
                stop.set();thread.join(timeout=15)
                self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
                for table in BusinessTable.objects.all():storage.drop_table(table)
