import os,subprocess,json
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .models import SchemaUpgrade,ToolPlan,PluginConfiguration


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class PlatformIntegrationBrowserTests(LiveServerTestCase):
    def test_upload_to_approval_notification_dashboard_and_ai(self):
        import threading
        from tempfile import TemporaryDirectory
        from datetime import timedelta
        from django.db import close_old_connections
        from django.utils import timezone
        from pipecloud.models import WorkflowInstance,WorkflowTask
        from plugins.approval.services import workflows
        from plugins.approval.services.timeouts import process
        from plugins.notifications.models import Notification
        from .job_worker import run_one
        from .models import Job
        with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('chain_browser','','Test-password-849372')
            app=Project.objects.create(project_name='完整链路')
            table=forms.save_definition(app,{'name':'链路订单','fields':[{'key':'code','label':'编号','type':'text','unique':True,'required':True},{'key':'amount','label':'金额','type':'money'},{'key':'status','label':'状态','type':'text'}]})
            workflows.publish(app,user,{'table_id':table.pk,'name':'链路审批','nodes':[
                {'name':'大额复核','kind':'approval','mode':'all','users':[user.pk],'when':{'field':'amount','op':'gt','value':'100'}},
                {'name':'正常审核','kind':'approval','mode':'all','users':[user.pk],'timeout_hours':1,'writeback':{'status':'approved'}}]})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            stop=threading.Event();errors=[]
            def worker():
                try:
                    while not stop.wait(0.2):
                        run_one()
                        WorkflowTask.objects.filter(instance__row__table=table,status='pending',reminded_at__isnull=True).update(due_at=timezone.now()-timedelta(seconds=1))
                        process()
                except Exception as exc:errors.append(exc)
                finally:close_old_connections()
            def model_response(messages,context,project=None,user=None):
                from plugins.assistant.services.assistant_tools import AssistantToolExecutor
                args={'widgets':[{'id':'approved','title':'审批通过金额','table_id':table.pk,'query':{'filter':{'field':'status','op':'eq','value':'approved'},'metrics':[{'name':'total','op':'sum','field':'amount'}]}}]}
                execution=AssistantToolExecutor(None,project=project,user=user).execute('dashboard_plan_metrics',json.dumps(args))
                yield 'action_plan',execution.action_plan
                yield 'done',{}
            thread=threading.Thread(target=worker);thread.start()
            try:
                script=Path(__file__).resolve().parents[2]/'frontend/tests/full-chain.browser.cjs'
                with patch('plugins.assistant.views.assistant.stream_answer',side_effect=model_response):
                    result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(table.rows.get().values['status'],'approved')
                instance=WorkflowInstance.objects.get(row__table=table);self.assertEqual(instance.status,'approved');self.assertEqual(instance.position,2)
                self.assertEqual(instance.tasks.count(),1)
                self.assertTrue(Notification.objects.filter(key__startswith='approval.overdue.').exists())
                self.assertEqual(Job.objects.get(project=app).status,'succeeded')
                self.assertEqual(ToolPlan.objects.get(project=app).status,'executed')
            finally:
                stop.set();thread.join(timeout=20);self.assertFalse(thread.is_alive());self.assertEqual(errors,[])
                for item in BusinessTable.objects.all():storage.drop_table(item)

    def test_detail_schema_and_ai_confirmation(self):
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('platform_browser','','Test-password-849372')
            app=Project.objects.create(project_name='集成验收')
            master=forms.save_definition(app,{'name':'主订单','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True},{'key':'customer','label':'客户','type':'text'}]})
            forms.save_row(app,master.pk,{'schemaRevision':1,'values':{'code':'MASTER-001','customer':'联动客户'}})
            child=forms.save_definition(app,{'name':'订单明细','fields':[{'key':'code','label':'行号','type':'text','required':True,'unique':True},{'key':'order','label':'订单','type':'text','reference':{'table':f'custom:{master.pk}','field':'code'}},{'key':'customer','label':'客户','type':'text','lookup':{'source':'order','field':'customer'}}]})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            def model_response(messages,context,project=None,user=None):
                # Only replace the model response source; execute a registered tool
                # through its actual executor and leave confirmation to the browser.
                from plugins.assistant.services.assistant_tools import AssistantToolExecutor
                arguments={'widgets':[{'id':'orders','title':'AI 订单数','table_id':master.pk,'query':{'metrics':[{'name':'count','op':'count'}]}}]}
                execution=AssistantToolExecutor(None,project=project,user=user).execute('dashboard_plan_metrics',json.dumps(arguments))
                yield 'action_plan',execution.action_plan
                yield 'delta',{'content':'请审阅计划后确认。'}
                yield 'done',{}
            script=Path(__file__).resolve().parents[2]/'frontend/tests/platform.browser.cjs'
            try:
                with patch('plugins.assistant.views.assistant.stream_answer',side_effect=model_response):
                    result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                row=child.rows.get();self.assertEqual(row.values['customer'],'联动客户');self.assertEqual(row.values['order'],'MASTER-001')
                self.assertEqual(SchemaUpgrade.objects.get(table=master).status,'completed')
                self.assertEqual(master.rows.get().values['note'],'已回填')
                self.assertEqual(ToolPlan.objects.get(project=app).status,'executed')
                self.assertEqual(PluginConfiguration.objects.get(project=app,plugin_id='dashboard').values['widgets'][0]['title'],'AI 订单数')
            finally:
                for table in BusinessTable.objects.all():storage.drop_table(table)
