import os
import subprocess
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTableRow
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class RecycleBrowserTests(LiveServerTestCase):
    def test_form_recycle_bin(self):
        user = get_user_model().objects.create_superuser('recycle_admin', '', 'Test-recycle-3992')
        app = Project.objects.create(project_name='回收站验收')
        table = forms.save_definition(app, {'name':'订单', 'fields':[
            {'key':'code','label':'编号','type':'text','unique':True,'required':True}]})
        try:
            for code in ['FIRST','SECOND','THIRD']:
                forms.save_row(app, table.pk, {'schemaRevision':1,'values':{'code':code}})
            self.client.force_login(user)
            env = {**os.environ,'ERP_TEST_BACKEND':self.live_server_url,
                   'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            script = Path(__file__).resolve().parents[2]/'frontend/tests/recycle.browser.cjs'
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            table.refresh_from_db()
            self.assertFalse(table.recycle_bin_enabled)
            self.assertFalse(BusinessTableRow.all_objects.filter(table=table).exists())
            self.assertEqual(storage.table_model(table).objects.count(),0)
        finally:
            storage.drop_table(table)
