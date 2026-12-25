import os,subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import Client,LiveServerTestCase,override_settings
from pipecloud.models import Project,BusinessTable,AccessRole,UserProjectRole
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .models import FormBehavior,ApplicationPlugin


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class UsabilityBrowserTests(LiveServerTestCase):
    def test_list_rules_and_public_help(self):
        with override_settings(PIPECLOUD_AI_API_KEY='',CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('usability_browser','','Test-password-849372')
            app=Project.objects.create(project_name='易用性验收')
            table=forms.save_definition(app,{'name':'验收订单','fields':[
                {'key':'code','label':'编号','type':'text','unique':True,'required':True},
                {'key':'quantity','label':'数量','type':'number','required':True},
                {'key':'price','label':'单价','type':'number'},
                {'key':'total','label':'合计','type':'money'},
                {'key':'status','label':'状态','type':'text'}]})
            for index in range(1,4):forms.save_row(app,table.pk,{'schemaRevision':1,'values':{'code':f'ITEM-{index}','quantity':str(index),'price':'5','status':'draft'}})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk),'ERP_TEST_TABLE':str(table.pk)}
            from .applications import create_application
            pipe_app=create_application(user,'教程与业务体验验收','pipecloud')
            env['ERP_TEST_PIPE_PROJECT']=str(pipe_app.pk)
            viewer=get_user_model().objects.create_user('usability_viewer')
            role=AccessRole.objects.create(name='业务成员',permissions=['project.view','form.view','pipecloud.view','pipecloud.run'])
            UserProjectRole.objects.create(user=viewer,project=pipe_app,role=role)
            viewer_client=Client();viewer_client.force_login(viewer)
            env['ERP_TEST_VIEW_SESSION']=viewer_client.session.session_key
            try:
                script=Path(__file__).resolve().parents[2]/'frontend/tests/usability.browser.cjs'
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=240)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                config=FormBehavior.objects.get(table=table)
                self.assertEqual(config.formulas,{'total':'quantity * price'})
                self.assertEqual(config.transitions['confirm']['label'],'确认单据')
                self.assertEqual(table.rows.count(),3)
                row=table.rows.get(values__code='ITEM-3')
                self.assertEqual(row.platform_metadata.state,'confirmed');self.assertEqual(row.values['total'],'20.00')
                self.assertEqual(row.values['status'],'confirmed')
                self.assertTrue(ApplicationPlugin.objects.filter(project=pipe_app,plugin_id='pipecloud',initialized_version__gt=0).exists())
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
