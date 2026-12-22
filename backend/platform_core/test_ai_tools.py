from datetime import timedelta
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied,ValidationError
from django.test import TransactionTestCase
from django.utils import timezone
from pipecloud.models import Project,AccessRole,UserProjectRole
from .context import Context
from .models import ToolPlan,PluginConfiguration,ConfigurationAudit
from . import ai_tools


class PluginToolTests(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('tool_actor')
        self.other=get_user_model().objects.create_user('tool_other')
        self.project=Project.objects.create(project_name='AI 工具测试')
        self.role=AccessRole.objects.create(name='看板助手',permissions=['assistant.use','dashboard.view','dashboard.edit','project.view','form.view'])
        for user in [self.user,self.other]:UserProjectRole.objects.create(user=user,project=self.project,role=self.role)
        self.ctx=Context(self.user,self.project)

    def plan(self):return ai_tools.execute(self.ctx,'dashboard_plan_metrics',{'widgets':[]})['plan']

    def test_model_can_only_prepare_and_confirmation_executes_once(self):
        plan=self.plan();self.assertFalse(PluginConfiguration.objects.exists())
        result=ai_tools.confirm(self.ctx,plan['id']);self.assertFalse(result['already_executed'])
        self.assertEqual(PluginConfiguration.objects.get().revision,1)
        self.assertTrue(ai_tools.confirm(self.ctx,plan['id'])['already_executed'])
        self.assertEqual(ConfigurationAudit.objects.count(),1)

    def test_plan_owner_expiration_and_code_fingerprint(self):
        plan=self.plan()
        with self.assertRaises(ToolPlan.DoesNotExist):ai_tools.confirm(Context(self.other,self.project),plan['id'])
        ToolPlan.objects.filter(pk=plan['id']).update(created_at=timezone.now()-timedelta(minutes=31))
        with self.assertRaises(ValidationError):ai_tools.confirm(self.ctx,plan['id'])
        plan=self.plan()
        with patch('platform_core.ai_tools.fingerprint',return_value='changed'),self.assertRaises(ValidationError):ai_tools.confirm(self.ctx,plan['id'])
        self.assertFalse(PluginConfiguration.objects.exists())

    def test_stale_configuration_and_revoked_permission_reject_execution(self):
        first=self.plan();second=self.plan();ai_tools.confirm(self.ctx,first['id'])
        with self.assertRaises(ValidationError):ai_tools.confirm(self.ctx,second['id'])
        third=self.plan();self.role.permissions=['assistant.use','dashboard.view','project.view'];self.role.save()
        with self.assertRaises(PermissionDenied):ai_tools.confirm(self.ctx,third['id'])
        self.assertEqual(PluginConfiguration.objects.get().revision,1)

    def test_read_tool_is_real_and_executor_emits_plan(self):
        from plugins.assistant.services.assistant_tools import AssistantToolExecutor
        executor=AssistantToolExecutor(None,project=self.project,user=self.user)
        names=[item['function']['name'] for item in executor.definitions]
        self.assertIn('dashboard_read_metrics',names);self.assertNotIn('save_data_dashboard',names)
        result=executor.execute('dashboard_read_metrics','{}');self.assertIn('widgets',result.content)
        result=executor.execute('dashboard_plan_metrics','{"widgets":[]}')
        self.assertIsNotNone(result.action_plan);self.assertFalse(PluginConfiguration.objects.exists())

    def test_http_plan_confirmation_requires_owner_and_existing_csrf_flow(self):
        plan=self.plan();self.client.force_login(self.other)
        url=f'/api/pipecloud/platform/ai/plans/{plan["id"]}/confirm/?project_id={self.project.pk}'
        self.assertEqual(self.client.post(url,{},content_type='application/json').status_code,404)
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(url,{},content_type='application/json').status_code,200)

    def test_model_sse_tool_loop_executes_real_registered_tool_without_confirming(self):
        import io,json
        from plugins.assistant.services.assistant_agent import stream_agent_events
        from plugins.assistant.services.assistant_tools import AssistantToolExecutor
        requests=[]
        def opener(request,timeout):
            body=json.loads(request.data);requests.append(body)
            delta={'tool_calls':[{'index':0,'id':'plan_call','type':'function','function':{'name':'dashboard_plan_metrics','arguments':'{"widgets":[]}'}}]} if len(requests)==1 else {'content':'请确认计划后执行。'}
            return io.BytesIO(('data: '+json.dumps({'choices':[{'delta':delta}]})+'\n\ndata: [DONE]\n').encode())
        events=list(stream_agent_events([{'role':'user','content':'生成看板计划'}],url='https://model.example/v1/chat/completions',key='test-key',model='test',tools=AssistantToolExecutor(None,project=self.project,user=self.user),opener=opener))
        self.assertEqual(len(requests),2)
        self.assertTrue(any(event.type=='action_plan' for event in events))
        self.assertTrue(any(message['role']=='tool' for message in requests[1]['messages']))
        self.assertEqual(ToolPlan.objects.get().status,'proposed')
        self.assertFalse(PluginConfiguration.objects.exists())
