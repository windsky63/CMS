from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from django.core.exceptions import ValidationError,PermissionDenied
from pipecloud.models import Project,BusinessTable,AccessRole,UserProjectRole
from pipecloud.services import business_tables as forms,business_table_storage as storage
from platform_core.context import Context
from platform_core.models import ConfigurationAudit
from platform_core.form_access import set_share
from .services import boards


class BoardTests(TransactionTestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('board_admin','','Test-password-849372')
        self.user=get_user_model().objects.create_user('board_viewer')
        self.project=Project.objects.create(project_name='指标看板');self.other=Project.objects.create(project_name='共享看板')
        self.role=AccessRole.objects.create(name='看板读者',permissions=['project.view','dashboard.view','form.view'])
        UserProjectRole.objects.create(user=self.user,project=self.project,role=self.role)
        self.ctx=Context(self.admin,self.project)
        self.table=forms.save_definition(self.project,{'name':'订单','fields':[{'key':'code','label':'单号','type':'text','unique':True,'required':True},{'key':'amount','label':'金额','type':'money'},{'key':'category','label':'类别','type':'text'}]})
        for code,amount,category in [('A','2.50','工程'),('B','5.50','工程'),('C','99','其他')]:forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':code,'amount':amount,'category':category}})
        self.widget={'id':'amount','title':'工程金额','table_id':self.table.pk,'chart':'bar','query':{'filter':{'field':'category','op':'eq','value':'工程'},'group_by':['category'],'metrics':[{'name':'value','op':'sum','field':'amount'}]}}

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def test_group_metrics_drill_and_history_restore(self):
        board=boards.save(self.ctx,{'revision':0,'widgets':[self.widget]})
        result=boards.results(self.ctx)['results'][0]['result']['groups'][0]
        self.assertEqual(result['value'],Decimal('8.00'))
        rows=boards.drill(self.ctx,{'widget_id':'amount','group':{'category':'工程'}})
        self.assertEqual(rows['total'],2)
        self.assertEqual(boards.drill(self.ctx,{'widget_id':'amount','group':{'category':'其他'}})['total'],0)
        first=ConfigurationAudit.objects.get()
        boards.save(self.ctx,{'revision':board['revision'],'widgets':[]})
        restored=boards.save(self.ctx,{'revision':2,'audit_id':first.pk},restore=True)
        self.assertEqual(restored['revision'],3);self.assertEqual(len(restored['widgets']),1)
        with self.assertRaises(ValidationError):boards.save(self.ctx,{'revision':1,'widgets':[]})

    def test_each_read_rechecks_form_permissions(self):
        boards.save(self.ctx,{'revision':0,'widgets':[self.widget]})
        ctx=Context(self.user,self.project)
        self.assertEqual(len(boards.results(ctx)['results']),1)
        with self.assertRaises(PermissionDenied):boards.save(ctx,{'revision':1,'widgets':[]})
        self.role.permissions=['project.view','dashboard.view'];self.role.save()
        with self.assertRaises(PermissionDenied):boards.results(ctx)

    def test_shared_form_revocation_blocks_board(self):
        set_share(self.project,self.admin,self.table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        ctx=Context(self.admin,self.other);boards.save(ctx,{'revision':0,'widgets':[self.widget]})
        self.assertEqual(len(boards.results(ctx)['results']),1)
        set_share(self.project,self.admin,self.table.pk,{'project_id':self.other.pk,'mode':'none','revision':1})
        with self.assertRaises(BusinessTable.DoesNotExist):boards.results(ctx)

    def test_http_contract_and_invalid_metrics(self):
        self.client.force_login(self.admin)
        url=f'/api/pipecloud/projects/{self.project.pk}/data-dashboard/board/'
        response=self.client.put(url,{'revision':0,'widgets':[self.widget]},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(self.client.get(url).status_code,200)
        response=self.client.post(url+'drill/',{'widget_id':'amount','group':{'amount':1}},content_type='application/json')
        self.assertEqual(response.status_code,400)

    def test_two_hops(self):
        source=self.table
        for name in ['订单行','分摊']:
            table=forms.save_definition(self.project,dict(name=name,fields=[
                dict(key='code',label='编号',unique=True,required=True),
                dict(key='parent',label='上级',reference=dict(table=f'custom:{source.pk}',field='code'))]))
            forms.save_row(self.project,table.pk,dict(schemaRevision=1,values=dict(code='A',parent='A')))
            source=table
        widget=dict(id='branches',title='跨表',table_id=source.pk,query=dict(
            related_group=dict(source='parent',via='parent',field='category',name='region'),
            metrics=[dict(name='total',op='count')]))
        boards.save(self.ctx,dict(revision=0,widgets=[widget]))
        self.assertEqual(boards.results(self.ctx)['results'][0]['result']['groups'],[dict(region='工程',total=1)])
        self.assertEqual(boards.drill(self.ctx,dict(widget_id='branches',group=dict(region='工程')))['total'],1)

    def test_relation_dimension_uses_target_scope_and_drill_matches_sum(self):
        customer=forms.save_definition(self.project,{'name':'客户','fields':[{'key':'code','label':'客户编号','type':'text','required':True,'unique':True},{'key':'region','label':'区域','type':'text'}]})
        forms.save_row(self.project,customer.pk,{'schemaRevision':1,'values':{'code':'C1','region':'华东'}})
        forms.save_row(self.project,customer.pk,{'schemaRevision':1,'values':{'code':'C2','region':'华东'}})
        orders=forms.save_definition(self.project,{'name':'关联订单','fields':[{'key':'code','label':'单号','type':'text','required':True,'unique':True},{'key':'customer','label':'客户','type':'text','reference':{'table':f'custom:{customer.pk}','field':'code'}},{'key':'amount','label':'金额','type':'money'}]})
        for code,who,amount in [('O1','C1','2'),('O2','C2','3'),('O3',None,'9')]:forms.save_row(self.project,orders.pk,{'schemaRevision':1,'values':{'code':code,'customer':who,'amount':amount}})
        widget={'id':'region','title':'按客户区域汇总','table_id':orders.pk,'query':{'related_group':{'source':'customer','field':'region','name':'region'},'metrics':[{'name':'total','op':'sum','field':'amount'}]}}
        boards.save(self.ctx,{'revision':0,'widgets':[widget]})
        groups=boards.results(self.ctx)['results'][0]['result']['groups']
        region=next(item for item in groups if item['region']=='华东');self.assertEqual(region['total'],Decimal('5'))
        self.assertEqual(boards.drill(self.ctx,{'widget_id':'region','group':{'region':'华东'}})['total'],2)
        self.assertEqual(boards.drill(self.ctx,{'widget_id':'region','group':{'region':None}})['total'],1)
        for table in [orders,customer]:set_share(self.project,self.admin,table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        ctx=Context(self.admin,self.other);boards.save(ctx,{'revision':0,'widgets':[widget]})
        set_share(self.project,self.admin,customer.pk,{'project_id':self.other.pk,'mode':'none','revision':1})
        with self.assertRaises(BusinessTable.DoesNotExist):boards.results(ctx)
