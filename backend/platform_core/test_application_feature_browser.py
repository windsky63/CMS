import os
from pathlib import Path
import subprocess
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings

from pipecloud.models import ApplicationMenu, BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行桌面浏览器验收')
class ApplicationFeatureBrowserTests(LiveServerTestCase):
    def test_existing_manual_application_can_enable_grouped_pipecloud(self):
        user = get_user_model().objects.create_superuser('feature_browser', '', 'Test-password-682934')
        project = Project.objects.create(project_name='可按需扩展的项目')
        table = forms.save_definition(project, {'name': '人工验收', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
        ]})
        row = forms.save_row(project, table.pk, {'schemaRevision': table.revision, 'values': {'code': 'KEEP-001'}})
        ApplicationMenu.objects.create(project=project, nodes=[
            {'id': 'manual', 'kind': 'group', 'name': '人工业务', 'children': [
                {'id': 'manual-form', 'kind': 'form', 'name': table.name, 'table_id': table.pk},
            ]},
        ])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_PROJECT': str(project.pk), 'ERP_TEST_TABLE': str(table.pk)}
        script = Path(__file__).resolve().parents[2] / 'frontend/tests/application-features.browser.cjs'
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(table.rows.get(pk=row.pk).values['code'], 'KEEP-001')
            self.assertEqual(project.business_tables.count(), 46)
        finally:
            for item in BusinessTable.objects.all():
                storage.drop_table(item)
