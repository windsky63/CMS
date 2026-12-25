import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行设计历史数据浏览器验收')
class DesignDataBrowserTests(LiveServerTestCase):
    def test_design_preview_cancel_convert_and_backfill(self):
        user = get_user_model().objects.create_superuser('design-history-browser')
        app = Project.objects.create(project_name='设计历史数据验收')
        table = forms.save_definition(app, {'name':'历史数据表', 'fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'quantity','label':'数量文本','type':'text'},
        ]})
        forms.save_row(app, table.pk, {'schemaRevision':1,'values':{'code':'A-1','quantity':'42'}})
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key, 'ERP_TEST_PROJECT':str(app.pk), 'ERP_TEST_TABLE':str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/design-data.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            table.refresh_from_db()
            self.assertEqual(table.name, '历史数据表新版')
            self.assertEqual(table.revision, 2)
            self.assertEqual(len(table.fields), 4)
            row = table.rows.get()
            self.assertEqual(row.values['quantity'], '42')
            self.assertEqual(str(row.values['field_1']), '42')
            self.assertIs(row.values['field_2'], False)
        finally:
            for item in BusinessTable.objects.all(): storage.drop_table(item)
