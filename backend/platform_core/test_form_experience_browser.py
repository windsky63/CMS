import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import Client, LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable, AccessRole, UserProjectRole, FormPresentation
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行表单体验验收')
class FormExperienceBrowserTests(LiveServerTestCase):
    def test_icon_colors_list_order_and_readonly_details(self):
        admin=get_user_model().objects.create_superuser('experience_admin','','Test-password-849372')
        viewer=get_user_model().objects.create_user('experience_viewer')
        app=Project.objects.create(project_name='应用完善验收')
        role=AccessRole.objects.create(name='只读成员',permissions=['project.view','form.view'])
        UserProjectRole.objects.create(user=viewer,project=app,role=role)
        table=forms.save_definition(app,{'name':'验收表单','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'zero','label':'数量','type':'integer'},
            {'key':'flag','label':'是否完成','type':'boolean'},
            {'key':'note','label':'备注','type':'text'},
            {'key':'payload','label':'附加信息','type':'json'},
            {'key':'finish','label':'计划完工','type':'date'},
            {'key':'begin','label':'计划开工','type':'date'},
        ]})
        row=forms.save_row(app,table.pk,{'schemaRevision':1,'values':{'code':'ROW-1','zero':0,'flag':False,'note':'完整备注内容'*40,'payload':{'count':0,'ok':False},'begin':'2026-05-12','finish':'2026-05-15'}})
        FormPresentation.objects.create(table=table,columns=['code','zero','flag','note','payload'],title_field='flag')
        self.client.force_login(admin)
        viewer_client=Client();viewer_client.force_login(viewer)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_VIEW_SESSION':viewer_client.session.session_key,'ERP_TEST_PROJECT':str(app.pk),'ERP_TEST_TABLE':str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]),patch('plugins.pipecloud.bootstrap.initialize'):
                result=subprocess.run(['node',str(Path(__file__).resolve().parents[2]/'frontend/tests/form-experience.browser.cjs')],
                                      env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            app.refresh_from_db()
            self.assertEqual(app.icon_background,'#123456')
            self.assertEqual(FormPresentation.objects.get(table=table).columns,['flag','code','zero','note'])
            row.refresh_from_db()
            self.assertEqual(row.revision,1)
            self.assertEqual(row.values['flag'],False)
            self.assertEqual(row.values['zero'],'0')
        finally:
            for item in BusinessTable.objects.all():storage.drop_table(item)
