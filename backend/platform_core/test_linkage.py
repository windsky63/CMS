from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from django.core.exceptions import ValidationError
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .data import DataContext,write
from .master_detail import save,children


class LinkageTests(TransactionTestCase):
    def setUp(self):
        self.actor=get_user_model().objects.create_superuser('linkage_admin','','Test-password-849372')
        self.project=Project.objects.create(project_name='主子表')
        self.ctx=DataContext(self.actor,self.project)
        self.master=forms.save_definition(self.project,{'name':'订单','fields':[{'key':'code','label':'单号','type':'text','unique':True,'required':True},{'key':'name','label':'客户','type':'text'}]})
        self.child=forms.save_definition(self.project,{'name':'明细','fields':[{'key':'code','label':'行号','type':'text','unique':True,'required':True},{'key':'order','label':'订单','type':'text','reference':{'table':f'custom:{self.master.pk}','field':'code'}},{'key':'customer','label':'客户','type':'text','lookup':{'source':'order','field':'name'}}]})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def body(self):
        return {'master':{'schemaRevision':1,'values':{'code':'O1','name':'客户一'}},'details':[{'table_id':self.child.pk,'field':'order','schemaRevision':1,'records':[{'values':{'code':'L1','customer':'伪造','order':'伪造'}}]}]}

    def test_conditional_fields_and_layout(self):
        condition = dict(field='code', op='eq', value='O1')
        node=dict(id='lines', type='detail', table_id=self.child.pk, field='order')
        master = forms.save_definition(self.project,dict(name='订单',revision=1,layout=[node],
            fields=[self.master.fields[0],dict(self.master.fields[1],visible_if=condition,required_if=condition)]),self.master.pk)
        body=self.body()
        body['master']['schemaRevision']=master.revision
        del body['master']['values']['name']
        with self.assertRaisesRegex(forms.TableError,'客户'):
            save(self.ctx,master.pk,body)
        body['master']['values']['code']='O2'
        save(self.ctx,master.pk,body)
        self.assertEqual(master.presentation.layout,[node])
        with self.assertRaises(forms.TableError):
            forms.validate_fields(self.project,[master.fields[0],dict(master.fields[1],visible_if=dict(condition,field='name'))])

    def test_atomic_save_uses_server_lookup_and_parent_key(self):
        result=save(self.ctx,self.master.pk,self.body())
        row=result['details'][0]['rows'][0]
        self.assertEqual(row['values']['customer'],'客户一');self.assertEqual(row['values']['order'],'O1')
        self.assertEqual(children(self.ctx,self.master.pk,result['master']['id'],self.child.pk,'order')['total'],1)

    def test_failed_detail_rolls_back_master_physical_and_history(self):
        body=self.body();body['details'][0]['records'].append({'values':{'code':'L1'}})
        with self.assertRaises(forms.TableError):save(self.ctx,self.master.pk,body)
        self.assertFalse(self.master.rows.exists());self.assertFalse(storage.table_model(self.master).objects.exists())
        self.assertFalse(self.child.rows.exists())

    def test_cannot_edit_detail_belonging_to_another_master(self):
        first=save(self.ctx,self.master.pk,self.body())
        body=self.body();body['master']['values']['code']='O2';body['details'][0]['records']=[{'id':first['details'][0]['rows'][0]['id'],'revision':1,'values':{'code':'changed'}}]
        with self.assertRaises(ValidationError):save(self.ctx,self.master.pk,body)
        self.assertEqual(self.master.rows.count(),1)

    def test_lookup_refreshes_after_source_changes_and_clears_when_empty(self):
        first=save(self.ctx,self.master.pk,self.body());parent=first['master'];child=first['details'][0]['rows'][0]
        write(self.ctx,self.master.pk,{'schemaRevision':1,'revision':parent['revision'],'values':{'name':'新客户'}},parent['id'])
        row=write(self.ctx,self.child.pk,{'schemaRevision':1,'revision':child['revision'],'values':{'customer':'伪造'}},child['id'])
        self.assertEqual(row['values']['customer'],'新客户')
        row=write(self.ctx,self.child.pk,{'schemaRevision':1,'revision':row['revision'],'values':{'order':None}},row['id'])
        self.assertIsNone(row['values']['customer'])

    def test_master_detail_http_and_share_readonly_enforcement(self):
        from .form_access import set_share
        other=Project.objects.create(project_name='共享消费')
        set_share(self.project,self.actor,self.master.pk,{'project_id':other.pk,'mode':'read','revision':0})
        set_share(self.project,self.actor,self.child.pk,{'project_id':other.pk,'mode':'read','revision':0})
        first=save(self.ctx,self.master.pk,self.body())
        self.client.force_login(self.actor)
        url=f'/api/pipecloud/platform/data/tables/{self.master.pk}/master-detail/?project_id={other.pk}'
        response=self.client.get(url+f'&row_id={first["master"]["id"]}&child_table_id={self.child.pk}&field=order')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['total'],1)
        self.assertEqual(self.client.post(url,self.body(),content_type='application/json').status_code,403)

    def test_detail_summary(self):
        from .master_detail import summary
        node=dict(id='lines',type='detail',table_id=self.child.pk,field='order',
                  summary=dict(op='count',where='code',value='L1'))
        table=forms.save_definition(self.project,dict(name=self.master.name,fields=self.master.fields,
                                    layout=[node],revision=1),self.master.pk)
        body=self.body()
        body['master']['schemaRevision']=table.revision
        body['details'][0]['records'].append(dict(values=dict(code='L2')))
        row=save(self.ctx,table.pk,body)['master']
        self.assertEqual(summary(self.ctx,table.pk,row['id'],'lines')['value'],1)

    def test_parent_chain_rejects_batch_cycle(self):
        parent=dict(key='parent',label='父级',reference=dict(table=f'custom:{self.master.pk}',field='code',tree=True))
        table=forms.save_definition(self.project,dict(name=self.master.name,revision=1,fields=[*self.master.fields,parent]),self.master.pk)
        a=forms.save_row(self.project,table.pk,dict(schemaRevision=table.revision,values=dict(code='A')))
        b=forms.save_row(self.project,table.pk,dict(schemaRevision=table.revision,values=dict(code='B',parent='A')))
        with self.assertRaises(forms.TableError):
            forms.update_rows(self.project,table.pk,[dict(id=a.pk,revision=a.revision,schemaRevision=table.revision,values=dict(parent='B'))])
        a.refresh_from_db()
        self.assertIsNone(a.values['parent'])

    def test_invalid_linkage_schema_rejected(self):
        fields=[dict(field) for field in self.child.fields]
        fields[-1]['lookup']={'source':'missing','field':'name'}
        with self.assertRaises(ValidationError):forms.save_definition(self.project,{'name':self.child.name,'fields':fields,'revision':1},self.child.pk)
