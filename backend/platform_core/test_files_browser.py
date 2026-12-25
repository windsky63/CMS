"""Opt-in real browser + Django live server + isolated MySQL integration check."""
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, AccessRole, UserProjectRole, BusinessTable
from pipecloud.services.business_table_storage import drop_table
from .models import StoredFile, FileVersion, FileAudit


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class FileCenterBrowserTests(LiveServerTestCase):
    def test_upload_version_download_trash_restore(self):
        with TemporaryDirectory() as directory, override_settings(
            PRIVATE_MEDIA_ROOT=directory,
            CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']],
        ):
            user = get_user_model().objects.create_user('file_browser', password='Browser-test-password-1029')
            app = Project.objects.create(project_name='文件浏览器验收')
            role = AccessRole.objects.create(name='文件维护', permissions=['project.view', 'project.edit', 'files.delete'])
            UserProjectRole.objects.create(user=user, project=app, role=role)
            self.client.force_login(user)
            env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                   'ERP_TEST_SESSION': self.client.session.session_key, 'ERP_TEST_PROJECT': str(app.pk)}
            script = Path(__file__).resolve().parents[2] / 'frontend/tests/files.browser.cjs'
            try:
                result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=100)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(StoredFile.objects.get(project=app).versions.count(), 2)
                self.assertIsNone(StoredFile.objects.get(project=app).deleted_at)
                self.assertEqual(FileVersion.objects.filter(file__project=app).count(), 2)
                self.assertTrue(FileAudit.objects.filter(project_id_value=app.pk, action='restored').exists())
            finally:
                for table in BusinessTable.objects.all(): drop_table(table)
