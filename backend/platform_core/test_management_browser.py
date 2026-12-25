import os
from pathlib import Path
import subprocess
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import Client, LiveServerTestCase, override_settings
from pipecloud.models import Project
from .models import AccountRole, FileRetentionPolicy
from .preset_roles import ensure


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class GlobalManagementBrowserTests(LiveServerTestCase):
    def test_global_directory_retention_and_activation_colors(self):
        admin=get_user_model().objects.create_superuser('management-browser')
        daily=get_user_model().objects.create_user('daily-browser')
        AccountRole.objects.create(user=daily,role=ensure())
        Project.objects.create(project_name='Browser application')
        self.client.force_login(admin)
        admin_session=self.client.session.session_key
        daily_client = Client()
        daily_client.force_login(daily)
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':admin_session,
                 'ERP_DAILY_SESSION':daily_client.session.session_key}
            script=Path(__file__).resolve().parents[2]/'frontend/tests/global-management.browser.cjs'
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(FileRetentionPolicy.objects.get(pk=1).days,45)

    def test_application_drag_preview_and_unique_icons(self):
        admin = get_user_model().objects.create_superuser('application-preview-admin')
        for index in range(12):
            Project.objects.create(project_name=f'Preview {index:02}',icon='purchase' if index == 0 else 'document')
        self.client.force_login(admin)
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
                   'ERP_TEST_SESSION':self.client.session.session_key}
            script = Path(__file__).resolve().parents[2]/'frontend/tests/application-preview.browser.cjs'
            result = subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
