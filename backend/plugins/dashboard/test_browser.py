import os,subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from platform_core.models import PluginConfiguration


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class MetricBoardBrowserTests(LiveServerTestCase):
    def test_configure_drill_delete_and_restore(self):
        self.run_board(False)

    def test_related_dimension_selection_and_drill(self):
        self.run_board(True)

    def run_board(self,related):
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('metric_browser','','Test-password-849372')
            app=Project.objects.create(project_name='指标浏览器验收')
            extra=[]
            if related:
                customers=forms.save_definition(app,{'name':'客户目录','fields':[{'key':'code','label':'客户号','type':'text','required':True,'unique':True},{'key':'region','label':'区域','type':'text'}]})
                forms.save_row(app,customers.pk,{'schemaRevision':1,'values':{'code':'C1','region':'华东'}})
                extra=[{'key':'customer','label':'客户','type':'text','reference':{'table':f'custom:{customers.pk}','field':'code'}}]
            table=forms.save_definition(app,{'name':'订单金额','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True},{'key':'amount','label':'金额','type':'money'},*extra]})
            forms.save_row(app,table.pk,{'schemaRevision':1,'values':{'code':'BOARD-001','amount':'12.30',**({'customer':'C1'} if related else {})}})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            if related:env['ERP_TEST_RELATED']='1'
            script=Path(__file__).resolve().parents[3]/'frontend/tests/boards.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                config=PluginConfiguration.objects.get(project=app,plugin_id='dashboard')
                self.assertEqual(config.revision,3);self.assertEqual(len(config.values['widgets']),1)
                if related:self.assertEqual(config.values['widgets'][0]['query']['related_group']['field'],'region')
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
