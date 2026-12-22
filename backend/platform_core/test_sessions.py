"""Authentication and form writes with every feature plugin turned off."""
import os
import subprocess
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import Client, LiveServerTestCase, TransactionTestCase, override_settings
from django.urls import include, path

from pipecloud.models import BusinessTable, OperationLog, Project
from pipecloud.services import business_table_storage as storage
from pipecloud.urls import CORE_URLPATTERNS
from .registry import installed
from .views import catalog


urlpatterns = [
    path('api/pipecloud/platform/plugins/', catalog),
    path('api/pipecloud/', include(CORE_URLPATTERNS)),
]


class CoreSessionMixin:
    def setUp(self):
        super().setUp()
        installed.cache_clear()
        self.addCleanup(installed.cache_clear)
        self.password = 'Test-password-994535'
        self.user = get_user_model().objects.create_superuser('base_admin', '', self.password)


@override_settings(ERP_ENABLED_PLUGINS=(), ROOT_URLCONF=__name__)
class SessionTests(CoreSessionMixin, TransactionTestCase):
    def test_login_csrf_form_write_and_logout_with_no_plugins(self):
        client = Client(enforce_csrf_checks=True)
        root = '/api/pipecloud/'
        session = root + 'accounts/session/'
        credentials = {'username': self.user.username, 'password': self.password}

        def csrf():
            return client.get(root + 'accounts/csrf/').json()['token']

        self.assertFalse(client.get(session).json()['authenticated'])
        self.assertEqual(client.post(session, credentials, content_type='application/json').status_code, 403)
        before = csrf()
        login = client.post(session, credentials, content_type='application/json', HTTP_X_CSRFTOKEN=before)
        self.assertTrue(login.json()['authenticated'])
        self.assertEqual(client.get(root + 'platform/plugins/').json()['plugins'], [])
        self.assertFalse(OperationLog.objects.filter(path=session).exists())
        project = Project.objects.create(project_name='纯基座')
        url = root + f'business-tables/?project_id={project.pk}'
        table = {'name': '编号表', 'fields': [{'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True}]}
        self.assertEqual(client.post(url, table, content_type='application/json', HTTP_X_CSRFTOKEN=before).status_code, 403)
        token = csrf()
        try:
            response = client.post(url, table, content_type='application/json', HTTP_X_CSRFTOKEN=token)
            self.assertEqual(response.status_code, 200, response.content)
            rows = root + f"business-tables/{response.json()['table']['id']}/rows/?project_id={project.pk}"
            result = client.post(rows, {'schemaRevision': 1, 'values': {'code': 'A'}},
                                 content_type='application/json', HTTP_X_CSRFTOKEN=token)
            self.assertEqual(result.status_code, 200, result.content)
            self.assertEqual(client.get(rows).json()['rows'][0]['values']['code'], 'A')
        finally:
            for item in BusinessTable.objects.all():
                storage.drop_table(item)
        self.assertFalse(client.delete(session, HTTP_X_CSRFTOKEN=token).json()['authenticated'])
        self.assertEqual(client.get(url).status_code, 401)


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行无插件浏览器验收')
@override_settings(ERP_ENABLED_PLUGINS=(), ROOT_URLCONF=__name__)
class SessionBrowserTests(CoreSessionMixin, LiveServerTestCase):
    def test_login_create_application_logout_without_plugins(self):
        script = Path(__file__).resolve().parents[2] / 'frontend/tests/session.browser.cjs'
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url, 'ERP_TEST_USERNAME': self.user.username,
               'ERP_TEST_PASSWORD': self.password}
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            result = subprocess.run(['node', str(script)], env=env, capture_output=True,
                                    text=True, encoding='utf-8', timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(list(Project.objects.values_list('project_name', flat=True)), ['纯基座应用'])
