import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行布局浏览器验收')
class FormLayoutBrowserTests(LiveServerTestCase):
    def test_layout_controls_and_record_forms(self):
        user = get_user_model().objects.create_superuser('layout-browser')
        app = Project.objects.create(project_name='布局验收')
        fields = [{'key': 'code', 'label': '编号', 'type': 'text', 'unique': True, 'required': True},
                  {'key': 'name', 'label': '名称', 'type': 'text'}, {'key': 'note', 'label': '说明', 'type': 'text'}]
        table = forms.save_definition(app, {'name': '布局表单', 'fields': fields})
        child = forms.save_definition(app,dict(name='订单行',fields=[
            dict(key='line',label='行号',required=True,unique=True),
            dict(key='parent',label='主单',reference=dict(table=f'custom:{table.pk}',field='code'))]))
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url, 'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2]/'frontend/tests/form-layout.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
            table.refresh_from_db()
            self.assertEqual(len(table.fields), 4)
            self.assertEqual(len(table.presentation.layout), 6)
            self.assertEqual(child.rows.get().values,{'line':'LINE-1','parent':'LAYOUT-1'})
            self.assertEqual(table.rows.get().values['note'], '标签中的内容')
        finally:
            for table in BusinessTable.objects.all(): storage.drop_table(table)
