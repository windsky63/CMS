import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skip
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import BusinessTable, ApplicationMenu, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.applications import create_application


@skip('旧版手动下一步和持久化练习已替换；运行 plugins.tutorials.test_runtime.RealBrowserTests 验收全部课程')
class GuidedTutorialBrowserTests(LiveServerTestCase):
    def test_sample_guides_complete_both_pipecloud_input_routes(self):
        import threading
        from django.db import close_old_connections
        from platform_core.job_worker import run_one
        user = get_user_model().objects.create_superuser('tutorial_routes')
        app = create_application(user, '教程双路线练习', 'pipecloud')
        self.client.force_login(user)
        stop = threading.Event()
        errors = []
        def worker():
            close_old_connections()
            try:
                while not stop.wait(.2):
                    run_one()
            except Exception as error:
                errors.append(str(error))
            finally:
                close_old_connections()
        thread = threading.Thread(target=worker, daemon=True)
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key, 'ERP_TEST_PROJECT':str(app.pk)}
        script = Path(__file__).resolve().parents[3] / 'frontend/tests/tutorials-routes.browser.cjs'
        with TemporaryDirectory() as directory, override_settings(PRIVATE_MEDIA_ROOT=directory, CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            thread.start()
            try:
                result = subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=240)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                library = self.client.get('/api/pipecloud/pipecloud/business/libraries/weld-library/', {'project_id':app.pk})
                self.assertEqual(library.status_code,200,library.content)
                self.assertEqual(library.json()['total'],2)
                geometry = self.client.get('/api/pipecloud/pipecloud/business/spools/', {'project_id':app.pk,'includeModel':'true'})
                self.assertEqual(geometry.status_code,200,geometry.content)
                self.assertTrue(geometry.json()['spools'])
            finally:
                stop.set(); thread.join(timeout=15)
                for item in BusinessTable.objects.all(): storage.drop_table(item)
        self.assertFalse(thread.is_alive())
        self.assertFalse(errors, errors)

    def test_all_courses_locate_their_first_operation(self):
        user = get_user_model().objects.create_superuser('tutorial_smoke')
        app = create_application(user, '基础教程定位练习')
        pipe = create_application(user, '施工教程定位练习', 'pipecloud')
        table = forms.save_definition(app, {'name':'练习台账', 'fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
        ]})
        ApplicationMenu.objects.create(project=app, nodes=[{'id':'exercise','kind':'form','name':table.name,'table_id':table.pk}])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key, 'ERP_TEST_PROJECT':str(app.pk), 'ERP_TEST_PIPE_PROJECT':str(pipe.pk)}
        script = Path(__file__).resolve().parents[3] / 'frontend/tests/tutorials-smoke.browser.cjs'
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=240)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        finally:
            for item in BusinessTable.objects.all(): storage.drop_table(item)

    def test_guided_creation_resume_and_real_record_save(self):
        user = get_user_model().objects.create_superuser('tutorial_browser')
        app = create_application(user, '教程浏览器练习')
        table = forms.save_definition(app, {'name':'练习台账','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'name','label':'名称','type':'text'},
            {'key':'note','label':'备注','type':'text'}]})
        ApplicationMenu.objects.create(project=app,nodes=[{'id':f'form-{table.pk}', 'name':table.name, 'table_id':table.pk, 'kind':'form'}])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key, 'ERP_TEST_PROJECT':str(app.pk)}
        script = Path(__file__).resolve().parents[3] / 'frontend/tests/tutorials.browser.cjs'
        with TemporaryDirectory() as directory, override_settings(PRIVATE_MEDIA_ROOT=directory, CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            try:
                result = subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(table.rows.count(),1)
                self.assertEqual(table.rows.first().values['code'],'DEMO-001')
                self.assertEqual(Project.objects.filter(project_name='教程新建应用').count(),1)
            finally:
                for item in BusinessTable.objects.all(): storage.drop_table(item)
