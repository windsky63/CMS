import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import ApplicationMenu, BusinessTable, Project
from .models import AccountRole, ApplicationDeletion
from .role_access import default_role


@skipUnless(os.environ.get('ERP_BROWSER_URL'), 'Set ERP_BROWSER_URL for browser integration')
class AccountManagementBrowserTests(LiveServerTestCase):
    def test_registration_default_scope_and_permanent_deletion(self):
        admin = get_user_model().objects.create_superuser('management_browser_admin', '', 'Browser-test-password-1029')
        app = Project.objects.create(project_name='浏览器权限应用')
        delete_app = Project.objects.create(project_name='浏览器待删除应用')
        table = BusinessTable.objects.create(project=app, name='授权表单', fields=[])
        BusinessTable.objects.create(project=app, name='隐藏表单', fields=[])
        ApplicationMenu.objects.create(project=app, nodes=[{'id': 'allowed-group', 'kind': 'group', 'name': '业务层级',
            'children': [{'id': 'allowed-form', 'kind': 'form', 'name': table.name, 'table_id': table.pk}]}])
        default_role()
        self.client.force_login(admin)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url, 'ERP_TEST_SESSION': self.client.session.session_key,
            'ERP_TEST_PROJECT': str(app.pk), 'ERP_DELETE_PROJECT': str(delete_app.pk)}
        script = Path(__file__).resolve().parents[2] / 'frontend/tests/account-management.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        user = get_user_model().objects.get(username='registered_browser_member')
        self.assertTrue(AccountRole.objects.filter(user=user, role=default_role()).exists())
        self.assertFalse(user.is_superuser)
        self.assertFalse(Project.objects.filter(pk=delete_app.pk).exists())
        self.assertEqual(ApplicationDeletion.objects.get(project_id_value=delete_app.pk).status, 'completed')
