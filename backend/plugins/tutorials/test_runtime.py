import os
import subprocess
import time
from unittest import skipUnless
from pathlib import Path
from urllib.request import urlopen
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, LiveServerTestCase, override_settings
from platform_core.applications import ensure_applications
from platform_core.models import PluginApplication
from pipecloud.models import BusinessTable, BusinessTableRow, Project
from pipecloud.services import business_table_storage as storage


class ExampleTests(TransactionTestCase):
    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)

    def test_fixed_example_is_repeatable_and_endpoint_is_read_only(self):
        ensure_applications(['tutorials'])
        ensure_applications(['tutorials'])
        self.assertEqual(Project.objects.count(), 0)
        self.assertFalse(PluginApplication.objects.filter(plugin_id='tutorials').exists())
        self.assertEqual(self.client.get('/api/pipecloud/platform/tutorials/example/').status_code, 401)
        learner = get_user_model().objects.create_user('example_learner')
        self.client.force_login(learner)
        data = self.client.get('/api/pipecloud/platform/tutorials/example/').json()
        self.assertIn('project', data)
        self.assertEqual(data['project']['id'], 900000000)
        self.assertEqual(self.client.get('/api/pipecloud/platform/tutorials/example/').json(), data)
        self.assertEqual(Project.objects.count(), 0)
        self.assertEqual(BusinessTable.objects.count(), 0)
        self.assertEqual(BusinessTableRow.objects.count(), 0)
        self.assertEqual(len(data['rows']), 2)
        self.assertFalse(learner.project_roles.exists())
        self.assertEqual(self.client.post('/api/pipecloud/platform/tutorials/example/', {}).status_code, 405)
        self.assertEqual(self.client.get('/api/pipecloud/platform/tutorials/example/?project_id=999').status_code, 400)

    def test_existing_tutorial_application_is_hidden_and_preserved(self):
        from platform_core.applications import visible_applications, application_types
        legacy = Project.objects.create(project_name='教程示例应用')
        PluginApplication.objects.create(plugin_id='tutorials', project=legacy)
        ordinary = Project.objects.create(project_name='教程示例应用')
        self.assertEqual(list(visible_applications(Project.objects.all()).values_list('id', flat=True)), [ordinary.pk])
        self.assertFalse(any(item['id'] == 'tutorials' for item in application_types()))
        self.client.force_login(get_user_model().objects.create_superuser('tutorial-admin'))
        users = self.client.get('/api/pipecloud/accounts/users/').json()
        roles = self.client.get('/api/pipecloud/accounts/roles/').json()
        for projects in (users['projects'], roles['applications']):
            self.assertNotIn(legacy.pk, [item['id'] for item in projects])
            self.assertIn(ordinary.pk, [item['id'] for item in projects])
        self.assertTrue(Project.objects.filter(pk=legacy.pk).exists())


class RealBrowserTests(LiveServerTestCase):
    @skipUnless(os.environ.get('ERP_TUTORIAL_BROWSER') == '1', '设置 ERP_TUTORIAL_BROWSER=1 执行真实浏览器验收')
    @override_settings(CSRF_TRUSTED_ORIGINS=['http://127.0.0.1:5176'])
    def test_real_proxy_first_start_and_temporary_changes(self):
        ensure_applications()
        user = get_user_model().objects.create_superuser('tutorial_rework_browser')
        from pipecloud.services import business_tables as forms
        project = Project.objects.create(project_name='真实业务草稿保护验证')
        forms.save_definition(project, {'name': '真实台账', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
        ]})
        self.client.force_login(user)
        root = Path(__file__).resolve().parents[3]
        env = {**os.environ, 'VITE_API_PROXY_TARGET': self.live_server_url,
               'VITE_DEV_PORT': '5176', 'VITE_DEV_HOST': '127.0.0.1',
               'ERP_BROWSER_URL': 'http://127.0.0.1:5176',
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_REAL_APP': str(project.pk),
               'ERP_PLAYWRIGHT_MODULE': str(root / '.dev-logs/browser-tools/node_modules/playwright'),
               'ERP_BROWSER_EXECUTABLE': 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
               'ERP_TUTORIAL_VITE_CACHE': str(root / '.dev-logs/tutorial-vite-cache'),
               'ERP_TEST_SCREENSHOT_DIR': str(root / '.dev-logs/tutorial-rework-screenshots')}
        log_path = root / '.dev-logs/tutorial-rework-vite.log'
        log_path.parent.mkdir(exist_ok=True)
        original_projects = list(Project.objects.values_list('id', 'project_name'))
        original_rows = list(BusinessTable.objects.values_list('id', 'revision'))
        original_values = list(BusinessTableRow.objects.order_by('id').values('id', 'values', 'revision'))
        with log_path.open('w', encoding='utf-8') as log:
            process = subprocess.Popen(['node', '--input-type=module', '-e',
                "import {createServer} from 'vite'; const server=await createServer({cacheDir:process.env.ERP_TUTORIAL_VITE_CACHE,server:{strictPort:true}}); await server.listen(); server.printUrls();"],
                cwd=root / 'frontend', env=env, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        self.fail(log_path.read_text(encoding='utf-8'))
                    try:
                        urlopen(env['ERP_BROWSER_URL'], timeout=1).close()
                        break
                    except OSError:
                        time.sleep(.1)
                result = subprocess.run(['node', str(root / 'frontend/tests/tutorials-rework.browser.cjs')],
                    cwd=root, env=env, capture_output=True, text=True, encoding='utf-8', timeout=360)
                (root / '.dev-logs/tutorial-rework-browser.log').write_text(result.stdout + result.stderr, encoding='utf-8')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(list(Project.objects.values_list('id', 'project_name')), original_projects)
                self.assertEqual(list(BusinessTable.objects.values_list('id', 'revision')), original_rows)
                self.assertEqual(list(BusinessTableRow.objects.order_by('id').values('id', 'values', 'revision')), original_values)
            finally:
                process.terminate()
                process.wait(timeout=10)
                for table in BusinessTable.objects.all():
                    storage.drop_table(table)


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 执行浏览器状态回归')
class CatalogStateBrowserTests(LiveServerTestCase):
    def test_reopening_discards_previous_feedback(self):
        ensure_applications()
        original_projects = list(Project.objects.values_list('id', 'project_name'))
        self.client.force_login(get_user_model().objects.create_superuser('tutorial-catalog-state'))
        root = Path(__file__).resolve().parents[3]
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key}
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            result = subprocess.run(['node',str(root/'frontend/tests/tutorial-catalog-state.browser.cjs')],
                                    env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(list(Project.objects.values_list('id', 'project_name')),original_projects)
        self.assertEqual(BusinessTable.objects.count(),0)
