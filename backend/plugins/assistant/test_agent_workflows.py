import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TransactionTestCase
from pipecloud.models import Project, BusinessTable, ApplicationMenu
from pipecloud.services import business_table_storage as storage
from platform_core.context import Context
from platform_core.ai_tools import execute, confirm, cancel
from plugins.dashboard.api import query_board, read_board, save_board
from .services.assistant import KNOWLEDGE
from .services.assistant_tools import AssistantToolExecutor
from .services.assistant_tools import AssistantToolError
from .services.table_proposals import apply


class AssistantKnowledgeTests(SimpleTestCase):
    def test_english_ui_context_and_local_guide_search(self):
        from django.test import override_settings
        from .services.assistant import validate_payload, stream_answer
        messages,context=validate_payload({'messages':[{'role':'user','content':'Can I sign in on multiple devices?'}],'context':{'locale':'en-US','route':'/home'}})
        self.assertEqual(context['locale'],'en-US')
        with self.assertRaises(ValueError):validate_payload({'messages':messages,'context':{'locale':'invalid'}})
        self.assertTrue(any(item.source.relative_path=='docs/application-access.md' for item in KNOWLEDGE.search(messages[0]['content'])))
        with override_settings(PIPECLOUD_AI_API_KEY=''):
            events=list(stream_answer(messages,context))
        self.assertTrue(any(kind=='delta' and data['content'].startswith('Local guide mode.') for kind,data in events))

    def test_current_guides_are_indexed_and_login_question_has_real_sources(self):
        status=KNOWLEDGE.status()
        self.assertTrue(status['configured'],status)
        self.assertGreaterEqual(status['documentCount'],18)
        hits=KNOWLEDGE.search('同一账号 不同机器 登录')
        self.assertTrue(any(hit.source.relative_path=='docs/application-access.md' for hit in hits))
        self.assertTrue(all('/development/' not in hit.source.relative_path for hit in KNOWLEDGE.chunks()))


class AgentWorkflowTests(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_superuser('agent_workflow')
        self.project=Project.objects.create(project_name='Agent workspace')
        self.ctx=Context(self.user,self.project)
        self.executor=AssistantToolExecutor(KNOWLEDGE,self.project,self.user)
        self.client.force_login(self.user)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def test_table_draft_can_use_native_types_and_waits_for_confirmation(self):
        draft=self.executor.execute('design_business_table',json.dumps({'name':'Invoice','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'amount','label':'金额','type':'money'},
            {'key':'count','label':'数量','type':'integer'},
            {'key':'time','label':'时间','type':'datetime'},
        ]})).table_proposal
        self.assertFalse(BusinessTable.objects.filter(project=self.project).exists())
        table=apply(self.project,self.user,draft['token'])
        listing=json.loads(self.executor.execute('get_business_tables','{}').content)
        self.assertEqual([item['id'] for item in listing['tables']],[table.pk])
        detail=json.loads(self.executor.execute('get_business_tables',json.dumps({'table_id':table.pk})).content)
        self.assertIn('money',[field['type'] for field in detail['tables'][0]['fields']])

    def test_dashboard_page_and_text_are_previewed_then_confirmed_idempotently(self):
        arguments={'page_id':'site-overview','name':'施工总览','widgets':[{'id':'heading','title':'标题','kind':'text','content':'施工日报','style':'title','width':12,'height':100}]}
        plan=execute(self.ctx,'dashboard_plan_page',arguments)['plan']
        self.assertFalse(ApplicationMenu.objects.filter(project=self.project).exists())
        first=confirm(self.ctx,plan['id'])
        self.assertFalse(first['already_executed'])
        self.assertTrue(confirm(self.ctx,plan['id'])['already_executed'])
        menu=ApplicationMenu.objects.get(project=self.project)
        self.assertEqual(menu.nodes[0]['kind'],'dashboard')
        result=query_board(self.ctx)
        self.assertEqual(result['widgets'][0]['content'],'施工日报')
        self.assertEqual(result['results'],[])

    def test_changed_menu_blocks_plan_and_does_not_write_config(self):
        arguments={'page_id':'overview','name':'总览','widgets':[]}
        plan=execute(self.ctx,'dashboard_plan_page',arguments)['plan']
        ApplicationMenu.objects.create(project=self.project,nodes=[{'id':'manual','kind':'group','name':'人工菜单','children':[]}])
        with self.assertRaises(ValidationError):confirm(self.ctx,plan['id'])
        self.assertEqual(read_board(self.ctx)['revision'],0)

    def test_cancelled_plan_cannot_be_confirmed(self):
        plan=execute(self.ctx,'dashboard_plan_page',{'page_id':'cancelled','name':'Cancelled','widgets':[]})['plan']
        self.assertTrue(cancel(self.ctx,plan['id'])['cancelled'])
        with self.assertRaises(ValidationError):confirm(self.ctx,plan['id'])
        self.assertFalse(ApplicationMenu.objects.filter(project=self.project).exists())

    def test_table_directory_and_detail_respect_form_scope(self):
        from pipecloud.models import AccessRole, UserProjectRole
        from pipecloud.services.business_tables import save_definition
        from platform_core.models import RoleScopePolicy, RoleApplicationAccess
        fields=[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]
        visible=save_definition(self.project,{'name':'可见表','fields':fields})
        hidden=save_definition(self.project,{'name':'私有表','fields':fields})
        user=get_user_model().objects.create_user('scoped_agent')
        role=AccessRole.objects.create(name='Scoped agent',permissions=['project.view','form.view','assistant.use'])
        UserProjectRole.objects.create(user=user,project=self.project,role=role)
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[visible.pk])
        executor=AssistantToolExecutor(KNOWLEDGE,self.project,user)
        result=json.loads(executor.execute('get_business_tables','{}').content)
        self.assertEqual([item['id'] for item in result['tables']],[visible.pk])
        with self.assertRaises(AssistantToolError):executor.execute('get_business_tables',json.dumps({'table_id':hidden.pk}))

    def test_text_layout_validation_and_history_owner_isolation(self):
        widget={'id':'heading','title':'标题','kind':'text','content':'<script>literal</script>','style':'title','width':6,'height':100}
        save_board(self.ctx,{'revision':0,'widgets':[widget]})
        self.assertEqual(read_board(self.ctx)['widgets'][0]['content'],widget['content'])
        with self.assertRaises(ValidationError):save_board(self.ctx,{'revision':1,'widgets':[{**widget,'width':7}]})
        path='/api/pipecloud/assistant/conversations/'
        owner=self.client.get(path).json()['storageScope']
        response=self.client.put(path,json.dumps([{'id':'chat-1','title':'One','messages':[{'role':'user','content':'hello'}]}]),content_type='application/json',HTTP_X_ASSISTANT_OWNER=owner)
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['revision'],1)
        delta={'revision':1,'order':['new','chat-1'],'changes':[{'id':'new','messages':[]}]}
        def update(data):
            return self.client.put(path,json.dumps(data),content_type='application/json',HTTP_X_ASSISTANT_OWNER=owner)
        self.assertEqual(update(delta).json()['revision'],2)
        self.assertEqual(update(delta).status_code,409)
        self.assertEqual(update([]).status_code,409)
        self.assertEqual(self.client.get(path).json()['conversations'][1]['messages'][0]['content'],'hello')
        self.assertEqual(update({'revision':2,'order':['chat-1'],'changes':[]}).status_code,200)
        self.assertEqual(len(self.client.get(path).json()['conversations']),1)
        self.client.force_login(get_user_model().objects.create_superuser('another_agent'))
        response=self.client.put(path,'[]',content_type='application/json',HTTP_X_ASSISTANT_OWNER=owner)
        self.assertEqual(response.status_code,403)
        self.assertEqual(self.client.get(path).json()['conversations'],[])
