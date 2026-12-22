from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from pipecloud.models import Project,BusinessTable,AccessRole,UserProjectRole
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .form_access import set_share
from .models import RecordMetadata,FormBehavior


class ListUsabilityTests(TransactionTestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('list_admin','','Test-password-849372')
        self.user=get_user_model().objects.create_user('list_reader')
        self.app=Project.objects.create(project_name='列表应用')
        self.other=Project.objects.create(project_name='其他应用')
        role=AccessRole.objects.create(name='列表查看',permissions=['form.view'])
        UserProjectRole.objects.create(user=self.user,project=self.app,role=role)
        self.table=forms.save_definition(self.app,{'name':'列表订单','fields':[{'key':'code','label':'编号','type':'text','unique':True,'required':True},{'key':'quantity','label':'数量','type':'number','required':True}]})
        self.rows=[forms.save_row(self.app,self.table.pk,{'schemaRevision':1,'values':{'code':str(index),'quantity':str(index)}}) for index in range(1,4)]
        self.client.force_login(self.admin)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def url(self,suffix,app=None):return f'/api/pipecloud/platform/data/tables/{self.table.pk}/{suffix}?project_id={(app or self.app).pk}'

    def post(self,suffix,body,app=None):return self.client.post(self.url(suffix,app),body,content_type='application/json')

    def test_saved_query_endpoints_removed(self):
        for method in ('get', 'post', 'delete'):
            self.assertEqual(getattr(self.client, method)(self.url('views/')).status_code, 404)

    def test_nested_empty_filter_groups_have_boolean_identity(self):
        for expression,total in [({},3),({'all':[]},3),({'any':[]},0),({'any':[{'all':[]}]},3),({'not':{}},0),({'all':[{'any':[{'all':[]}]},{'field':'quantity','op':'gte','value':'2'}]},2)]:
            result=self.post('query/',{'filter':expression})
            self.assertEqual(result.status_code,200,result.content)
            self.assertEqual(result.json()['total'],total,expression)

    def test_batch_delete_rolls_back_prior_rows_on_version_or_state_conflict(self):
        body={'schemaRevision':1,'records':[{'id':row.pk,'revision':1} for row in self.rows]}
        body['records'][-1]['revision']=0
        self.assertEqual(self.post('batch-delete/',body).status_code,400)
        self.assertEqual(self.table.rows.count(),3)
        body['records'][-1]['revision']=1
        FormBehavior.objects.create(table=self.table,locked_states=['confirmed'])
        RecordMetadata.objects.filter(row=self.rows[-1]).update(state='confirmed')
        self.assertEqual(self.post('batch-delete/',body).status_code,400)
        self.assertEqual(self.table.rows.count(),3)
        self.assertEqual(storage.table_model(self.table).objects.count(),3)

    def test_batch_delete_permission_schema_scope_and_success(self):
        body={'schemaRevision':1,'records':[{'id':row.pk,'revision':1} for row in self.rows]}
        self.client.force_login(self.user);self.assertEqual(self.post('batch-delete/',body).status_code,403)
        self.client.force_login(self.admin)
        self.assertEqual(self.post('batch-delete/',{**body,'schemaRevision':0}).status_code,400)
        self.assertEqual(self.post('batch-delete/',body,self.other).status_code,404)
        set_share(self.app,self.admin,self.table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        self.assertEqual(self.post('batch-delete/',body,self.other).status_code,403)
        response=self.post('batch-delete/',body);self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['deleted'],3);self.assertEqual(self.table.rows.count(),0)

    def test_labeled_action_and_capabilities_use_existing_permissions(self):
        config={'revision':0,'transitions':{'confirm':{'label':'确认单据','from':['draft'],'to':'confirmed','permission':'form.record.edit','set':{'quantity':'8'}}},'locked_states':['confirmed']}
        result=self.client.put(self.url('behavior/'),config,content_type='application/json');self.assertEqual(result.status_code,200,result.content)
        self.assertTrue(result.json()['permission_options'])
        self.assertEqual(self.client.get(self.url('capabilities/')).json()['actions'][0]['label'],'确认单据')
        result=self.post(f'rows/{self.rows[0].pk}/actions/confirm/',{'schemaRevision':1,'revision':1});self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()['row']['state'],'confirmed');self.assertEqual(result.json()['row']['values']['quantity'],'8')
        self.client.force_login(self.user);self.assertEqual(self.client.get(self.url('capabilities/')).json()['actions'],[])
