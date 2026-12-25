import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行浏览器验收')
class FormCreationBrowserTests(LiveServerTestCase):
    def test_blank_creation_designed_layout_and_record_drawer(self):
        admin = get_user_model().objects.create_superuser('form-creation-browser')
        app = Project.objects.create(project_name='表单搭建验收')
        self.client.force_login(admin)
        environment = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                       'ERP_TEST_SESSION': self.client.session.session_key, 'ERP_TEST_PROJECT': str(app.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/form-creation.browser.cjs')],
                                        env=environment, capture_output=True, text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            table = BusinessTable.objects.get(project=app, name='侧栏布局验收')
            self.assertEqual([field['key'] for field in table.fields], ['field_1', 'code'])
            self.assertEqual([field['layout']['span'] for field in table.fields], [6, 6])
            self.assertEqual(table.rows.get().values, {'code': 'NEW-1', 'field_1': '右侧填写'})
        finally:
            for table in BusinessTable.objects.all(): storage.drop_table(table)
