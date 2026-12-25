import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project
from .registry import installed


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行系统设置浏览器验收')
class SystemSettingsBrowserTests(LiveServerTestCase):
    def run_browser(self, user, plugin=False, project=None):
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_SETTINGS_PLUGIN': str(int(plugin)),
               'ERP_TEST_PROJECT': str(project.pk) if project else ''}
        installed.cache_clear()
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/system-settings.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            installed.cache_clear()

    def test_preferences_available_to_members_without_plugins(self):
        user = get_user_model().objects.create_user('settings_member')
        with override_settings(ERP_ENABLED_PLUGINS=(), ROOT_URLCONF='platform_core.test_sessions'):
            self.run_browser(user)

    def test_pipecloud_settings_migration_and_assistant_icon(self):
        user = get_user_model().objects.create_superuser('settings_admin', '', 'Test-password-849372')
        project = Project.objects.create(project_name='设置验收应用')
        # Preferences must not need business-table provisioning or business API calls.
        with patch('plugins.pipecloud.bootstrap.initialize'):
            from .application_features import enable_application_plugin
            enable_application_plugin(project, user, 'pipecloud')
            self.run_browser(user, plugin=True, project=project)
