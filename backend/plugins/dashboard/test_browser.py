import os,subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project,BusinessTable,ApplicationMenu
from pipecloud.services import business_tables as forms,business_table_storage as storage
from platform_core.models import PluginConfiguration
from .services import boards


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class MetricBoardBrowserTests(LiveServerTestCase):
    def test_interactive_filters(self):
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('interactive_board')
            app=Project.objects.create(project_name='图表联动验收')
            table=forms.save_definition(app,dict(name='材料',fields=[
                dict(key='code',label='材料编号',required=True,unique=True),
                dict(key='kind',label='类别'),dict(key='day',label='进场日期',type='date')]))
            try:
                for i in range(22):
                    forms.save_row(app,table.pk,dict(schemaRevision=1,values=dict(code='MAT'+str(i),kind='A' if i<2 else 'B',day='2026-01-01')))
                ApplicationMenu.objects.create(project=app,nodes=[dict(id='stats',name='统计',kind='dashboard'),dict(id='stock',name='材料',kind='form',table_id=table.pk)])
                common=dict(kind='metric',table_id=table.pk,bindings=[dict(name='材料类别',field='kind',op='eq')])
                metrics=[dict(name='数量',op='count')]
                widgets=[dict(**common,id='pstats__stat',title='分类',chart='table',link='材料类别',query=dict(group_by=['kind'],metrics=metrics)),
                         dict(**common,id='pstats__lines',title='原始记录',chart='details',columns_data=['code'],query=dict(metrics=metrics))]
                from platform_core.context import Context
                boards.save(Context(user,app),dict(revision=0,widgets=widgets))
                self.client.force_login(user)
                env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
                script=Path(__file__).resolve().parents[3]/'frontend/tests/board-filters.browser.cjs'
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=75)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            finally:
                storage.drop_table(table)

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
            ApplicationMenu.objects.create(project=app,nodes=[
                {'id':'board-main','name':'订单看板','kind':'dashboard'},
                {'id':'board-other','name':'其他看板','kind':'dashboard'},
                {'id':'orders','name':table.name,'kind':'form','table_id':table.pk},
            ])
            PluginConfiguration.objects.create(project=app,plugin_id='dashboard',values={'widgets':[
                {'id':'pboard_other__text','kind':'text','title':'其他页面标题','content':'保留其他页面','style':'title','width':12,'height':100},
            ]})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            if related:env['ERP_TEST_RELATED']='1'
            script=Path(__file__).resolve().parents[3]/'frontend/tests/boards.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                config=PluginConfiguration.objects.get(project=app,plugin_id='dashboard')
                self.assertGreaterEqual(config.revision,4)
                self.assertTrue(any(widget['id']=='pboard_other__text' for widget in config.values['widgets']))
                metric=next(widget for widget in boards.iter_widgets(config.values['widgets']) if widget.get('kind')=='metric')
                if related:self.assertEqual(metric['query']['related_group']['field'],'region')
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
