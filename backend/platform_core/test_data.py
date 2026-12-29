from decimal import Decimal
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TransactionTestCase
from pipecloud.models import Project,BusinessTable,BusinessTableRow,AccessRole,UserProjectRole
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .data import DataContext,query,write,batch
from .models import RecordRevision,FormBehavior
from .form_access import set_share
from .record_lifecycle import delete,restore
from .registry import Plugin


class CommonDataTests(TransactionTestCase):
    def setUp(self):
        users=get_user_model()
        self.admin=users.objects.create_superuser('data_admin','','Test-password-849372')
        self.editor=users.objects.create_user('data_editor')
        self.viewer=users.objects.create_user('data_viewer')
        self.outsider=users.objects.create_user('outsider')
        self.project=Project.objects.create(project_name='公共数据测试')
        self.other=Project.objects.create(project_name='消费应用')
        for user,codes in [(self.editor,['project.view','form.view','form.record.create','form.record.edit','form.record.delete']),
                           (self.viewer,['project.view','form.view'])]:
            role=AccessRole.objects.create(name=user.username,permissions=codes)
            UserProjectRole.objects.create(user=user,project=self.project,role=role)
        self.table=forms.save_definition(self.project,{'name':'订单','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'quantity','label':'数量','type':'number'},
            {'key':'price','label':'单价','type':'number'},
            {'key':'total','label':'合计','type':'number'},
            {'key':'category','label':'分类','type':'text'}]})
        self.ctx=DataContext(self.editor,self.project,'test')
        self.adminctx=DataContext(self.admin,self.project,'test')
        self.client.force_login(self.admin)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def create(self,code,quantity=None,**values):
        return write(self.ctx,self.table.pk,{'schemaRevision':self.table.revision,'values':{'code':code,'quantity':quantity,**values}})

    def url(self,suffix='query/'):
        return f'/api/pipecloud/platform/data/tables/{self.table.pk}/{suffix}?project_id={self.project.pk}'

    def test_local_reads_and_writes_do_not_enumerate_shared_forms(self):
        from unittest.mock import patch
        with patch('platform_core.form_access.private_form_query', side_effect=AssertionError('不应查询跨应用授权')):
            self.create('local')
            self.assertEqual(query(self.ctx, self.table.pk)['total'], 1)

    def test_disabled_source_hides_shared_form_and_keeps_grants_for_reenable(self):
        from django.test import override_settings
        from .models import ApplicationInstance
        from .registry import installed
        from unittest.mock import patch
        plugin = Plugin('example', default_application={'name': '示例', 'entry': '/example'})
        registry = patch('platform_core.applications.validation_registry', return_value=[plugin])
        registry.start(); self.addCleanup(registry.stop)
        ApplicationInstance.objects.create(project=self.project, plugin_id='example')
        set_share(self.project, self.admin, self.table.pk, {'project_id': self.other.pk, 'mode': 'write', 'revision': 0})
        consumer = DataContext(self.admin, self.other)
        self.create('keep')
        with patch('platform_core.applications.validation_registry', return_value=[]):
            installed.cache_clear()
            try:
                with self.assertRaises(BusinessTable.DoesNotExist):
                    query(self.adminctx, self.table.pk)
                with self.assertRaises(BusinessTable.DoesNotExist):
                    query(consumer, self.table.pk)
                with self.assertRaises(BusinessTable.DoesNotExist):
                    write(consumer, self.table.pk, {'schemaRevision': 1, 'values': {'code': 'skip'}})
            finally:
                installed.cache_clear()
        self.assertEqual(query(consumer, self.table.pk)['total'], 1)

    def test_disabled_consumer_cannot_use_existing_grant(self):
        from django.test import override_settings
        from .models import ApplicationInstance
        from .registry import installed
        from unittest.mock import patch
        plugin = Plugin('example', default_application={'name': '示例', 'entry': '/example'})
        registry = patch('platform_core.applications.validation_registry', return_value=[plugin])
        registry.start(); self.addCleanup(registry.stop)
        ApplicationInstance.objects.create(project=self.other, plugin_id='example')
        set_share(self.project, self.admin, self.table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 0})
        consumer = DataContext(self.admin, self.other)
        with patch('platform_core.applications.validation_registry', return_value=[]):
            installed.cache_clear()
            try:
                with self.assertRaises(BusinessTable.DoesNotExist):
                    query(consumer, self.table.pk)
            finally:
                installed.cache_clear()
        self.assertEqual(query(consumer, self.table.pk)['total'], 0)

    def test_typed_filter_sort_group_and_nulls_on_mysql(self):
        self.create('A','2',category='材料');self.create('B','10',category='材料');self.create('C',None,category='其他')
        result=query(self.ctx,self.table.pk,{'filter':{'field':'quantity','op':'gt','value':'5'},'sort':[{'field':'quantity','direction':'desc'}]})
        self.assertEqual([row['values']['code'] for row in result['rows']],['B'])
        summary=query(self.ctx,self.table.pk,{'group_by':['category'],'metrics':[{'name':'sum_quantity','op':'sum','field':'quantity'},{'name':'records','op':'count'}]})
        item=next(item for item in summary['groups'] if item['category']=='材料')
        self.assertEqual(item['sum_quantity'],Decimal('12'));self.assertEqual(item['records'],2)
        nulls=query(self.ctx,self.table.pk,{'filter':{'field':'quantity','op':'isnull','value':True}})
        self.assertEqual(nulls['rows'][0]['values']['code'],'C')

    def test_application_roles_sharing_and_no_deep_permission_configuration(self):
        self.create('A','2')
        with self.assertRaises(PermissionDenied):query(DataContext(self.outsider,self.project),self.table.pk)
        with self.assertRaises(PermissionDenied):write(DataContext(self.viewer,self.project),self.table.pk,{'schemaRevision':1,'values':{'code':'B'}})
        set_share(self.project,self.admin,self.table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        consumer=DataContext(self.admin,self.other)
        self.assertEqual(query(consumer,self.table.pk)['total'],1)
        with self.assertRaises(PermissionDenied):write(consumer,self.table.pk,{'schemaRevision':1,'values':{'code':'B'}})
        self.assertEqual(self.client.get(self.url('policy/')).status_code,404)

    def test_batch_is_atomic_including_physical_rows_audit_and_events(self):
        from .models import Event
        with self.assertRaises(forms.TableError):
            batch(self.ctx,self.table.pk,{'schemaRevision':1,'records':[{'values':{'code':'same'}},{'values':{'code':'same'}}]})
        self.assertFalse(self.table.rows.exists())
        self.assertFalse(storage.table_model(self.table).objects.exists())
        self.assertFalse(RecordRevision.objects.filter(table_id_value=self.table.pk).exists())
        self.assertFalse(Event.objects.filter(name='record.created').exists())

    def test_numeric_required_and_current_user_default(self):
        fields=[*self.table.fields,dict(key='responsible',type='member',label='经办人',initial={'mode':'actor'})]
        fields[4]={**fields[4],'required_if':dict(field='quantity',op='gt',value='9.00')}
        self.table=forms.save_definition(self.project,dict(name='订单',fields=fields,revision=1),self.table.pk)
        self.assertEqual(self.create('A',8)['values']['responsible'],self.editor.pk)
        with self.assertRaises(forms.TableError):
            self.create('B',10)
        self.assertEqual(self.create('B',10,category='X')['values']['category'],'X')

    def test_formula_preview_is_scoped_and_does_not_write(self):
        self.client.put(self.url('behavior/'),dict(revision=0,formulas=dict(total='quantity * price')),content_type='application/json')
        sample=dict(values=dict(quantity=5,price=4))
        url=self.url('formula-preview/')
        self.assertEqual(self.client.post(url,{**sample,'expression':'round(quantity / price,2)'},content_type='application/json').json()['result'],'1.25')
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.post(url,sample,content_type='application/json').json()['values'],{'total':'20'})
        self.assertEqual(self.client.post(url,{**sample,'expression':'price'},content_type='application/json').status_code,403)
        self.assertFalse(self.table.rows.exists())

    def test_formulas_and_validation_apply_to_legacy_http_and_raw_service(self):
        response=self.client.put(self.url('behavior/'),{'revision':0,'formulas':{'total':'round(quantity * price, 2)'},
            'rules':[{'field':'quantity','op':'gte','value':0,'message':'数量不能为负数'}]},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        row=self.create('A','3',price='2.5',total='999')
        self.assertEqual(row['values']['total'],'7.5')
        with self.assertRaises(ValidationError):forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':'BAD','quantity':'-1','price':'1'}})
        url=f'/api/pipecloud/business-tables/{self.table.pk}/rows/?project_id={self.project.pk}'
        self.assertEqual(self.client.post(url,{'schemaRevision':1,'values':{'code':'BAD','quantity':'-1'}},content_type='application/json').status_code,400)
        self.assertEqual(self.table.rows.count(),1)
        revision=RecordRevision.objects.get(table_id_value=self.table.pk,action='created')
        self.assertEqual(revision.actor_id,self.editor.pk);self.assertEqual(revision.source,'test')

    def test_registered_plugin_hook_cannot_be_bypassed_by_ordinary_edit(self):
        def validate(ctx,table,values,previous,row,operation):
            if values.get('code')=='DENY':raise ValidationError('插件规则拒绝此编号')
        plugin=Plugin('example',record_hooks=('plugins.example.validate',))
        with patch('platform_core.record_rules.installed',return_value=(plugin,)),patch('platform_core.record_rules.import_string',return_value=validate):
            with self.assertRaises(ValidationError):self.create('DENY')
            with self.assertRaises(ValidationError):forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':'DENY'}})
        self.assertFalse(self.table.rows.exists())

    def test_default_permanent_delete_and_stale_confirmation(self):
        row = self.create('A')
        self.assertFalse(forms.describe(self.table)['recycleBinEnabled'])
        url = f"/api/pipecloud/business-tables/{self.table.pk}/rows/{row['id']}/?project_id={self.project.pk}"
        self.client.force_login(self.editor)
        for version in (None, self.table.revision + 1):
            result = self.client.delete(url, {'revision':row['revision'],'schemaRevision':version},content_type='application/json')
            self.assertEqual(result.status_code,400,result.content)
        self.assertTrue(self.table.rows.exists())
        result = self.client.delete(url, {'revision':row['revision'],'schemaRevision':self.table.revision},content_type='application/json')
        self.assertTrue(result.json()['purged'])
        self.assertFalse(BusinessTableRow.all_objects.filter(pk=row['id']).exists())
        self.assertTrue(RecordRevision.objects.filter(row_id_value=row['id'],action='purged').exists())
        self.create('A')

    def test_form_setting_preserves_previous_trash(self):
        def configure(enabled):
            self.table = forms.save_definition(self.project, dict(forms.describe(self.table),recycleBinEnabled=enabled), self.table.pk)
        with self.assertRaises(forms.TableError): configure('false')
        configure(True)
        row = self.create('A')
        self.assertFalse(delete(self.project,self.editor,self.table.pk,row['id'],row['revision'])['purged'])
        configure(False)
        item = BusinessTableRow.all_objects.get(pk=row['id'])
        self.assertEqual(self.client.get(self.url('trash/')).status_code,400)
        with self.assertRaises(ValidationError):
            delete(self.project,self.editor,self.table.pk,item.pk,item.revision,purge=True)
        with self.assertRaises(ValidationError):
            restore(self.project,self.editor,self.table.pk,item.pk,item.revision,self.table.revision)
        configure(True)
        self.assertEqual(self.client.get(self.url('trash/')).json()['total'],1)
        restore(self.project,self.editor,self.table.pk,item.pk,item.revision,self.table.revision)
        self.assertTrue(self.table.rows.filter(pk=item.pk).exists())

    def test_empty_trash_checks_snapshot_and_permissions_and_rolls_back(self):
        from .record_lifecycle import trash_summary, empty_and_disable
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        a,b = self.create('A'), self.create('B')
        delete(self.project,self.editor,self.table.pk,a['id'],a['revision'])
        previous = trash_summary(self.table)
        delete(self.project,self.editor,self.table.pk,b['id'],b['revision'])
        summary = trash_summary(self.table)
        url = f'/api/pipecloud/business-tables/{self.table.pk}/?project_id={self.project.pk}'
        body = dict(forms.describe(self.table),recycleBinEnabled=False,emptyTrashVersion=previous['version'])
        response = self.client.patch(url,body,content_type='application/json')
        self.assertEqual(response.status_code,400,response.content)
        with self.assertRaises(PermissionDenied):
            empty_and_disable(self.project,self.viewer,self.table,summary['version'])
        original = storage.delete_row
        def fail_second(table, row):
            if row.pk == b['id']: raise ValidationError('删除中断')
            original(table, row)
        with patch.object(storage,'delete_row',side_effect=fail_second), self.assertRaises(ValidationError):
            empty_and_disable(self.project,self.admin,self.table,summary['version'])
        self.table.refresh_from_db()
        self.assertTrue(self.table.recycle_bin_enabled)
        self.assertEqual(trash_summary(self.table),summary)
        self.assertEqual(storage.table_model(self.table).objects.count(),2)
        body['emptyTrashVersion'] = summary['version']
        response = self.client.patch(url,body,content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertFalse(response.json()['table']['recycleBinEnabled'])
        self.assertEqual(trash_summary(self.table)['count'],0)
        self.assertEqual(storage.table_model(self.table).objects.count(),0)

    def test_soft_delete_restore_identity_and_history(self):
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        row=self.create('A','3')
        delete(self.project,self.editor,self.table.pk,row['id'],row['revision'])
        self.assertFalse(BusinessTableRow.objects.filter(pk=row['id']).exists())
        self.assertTrue(BusinessTableRow.all_objects.filter(pk=row['id']).exists())
        self.assertEqual(query(self.ctx,self.table.pk)['total'],0)
        item=BusinessTableRow.all_objects.get(pk=row['id'])
        restored=restore(self.project,self.editor,self.table.pk,row['id'],item.revision,1)
        self.assertEqual(restored.pk,row['id']);self.assertEqual(restored.values['code'],'A')
        revisions=list(RecordRevision.objects.filter(row_id_value=row['id']).order_by('id'))
        self.assertEqual([r.action for r in revisions],['created','deleted','restore'])
        self.assertTrue(revisions[-1].previous['deleted']);self.assertFalse(revisions[-1].current['deleted'])
        response=self.client.get(self.url(f'rows/{row["id"]}/history/'))
        self.assertEqual(len(response.json()['revisions']),3)

    def test_trash_reserves_unique_keys_and_prevents_destructive_schema_changes(self):
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        row=self.create('A','3');delete(self.project,self.editor,self.table.pk,row['id'],row['revision'])
        with self.assertRaises(forms.TableError):self.create('A','4')
        fields=[f for f in self.table.fields if f['key']!='quantity']
        with self.assertRaises(forms.TableError):forms.save_definition(self.project,{'name':self.table.name,'revision':1,'fields':fields},self.table.pk)
        item=BusinessTableRow.all_objects.get(pk=row['id'])
        delete(self.project,self.editor,self.table.pk,row['id'],item.revision,purge=True)
        self.assertFalse(BusinessTableRow.all_objects.filter(pk=row['id']).exists())
        self.create('A','4')

    def test_trash_uses_existing_view_and_edit_permissions_and_sharing(self):
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        row=self.create('A','3')
        delete(self.project,self.editor,self.table.pk,row['id'],row['revision'])
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.url('trash/')).status_code,403)
        writer=get_user_model().objects.create_user('blind_writer')
        role=AccessRole.objects.create(name='仅写入',permissions=['form.record.edit'])
        UserProjectRole.objects.create(user=writer,project=self.project,role=role)
        self.client.force_login(writer)
        self.assertEqual(self.client.get(self.url('trash/')).status_code,403)
        self.client.force_login(self.editor)
        response=self.client.get(self.url('trash/'))
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['rows'][0]['values']['code'],'A')
        set_share(self.project,self.admin,self.table.pk,{'project_id':self.other.pk,'mode':'read','revision':0})
        self.client.force_login(self.admin)
        url=f'/api/pipecloud/platform/data/tables/{self.table.pk}/trash/?project_id={self.other.pk}'
        self.assertEqual(self.client.get(url).status_code,200)
        item=BusinessTableRow.all_objects.get(pk=row['id'])
        url=f'/api/pipecloud/platform/data/tables/{self.table.pk}/rows/{row["id"]}/restore/?project_id={self.other.pk}'
        response=self.client.post(url,{'revision':item.revision,'schemaRevision':1},content_type='application/json')
        self.assertEqual(response.status_code,403)

    def test_optimistic_write_preserves_unmentioned_values(self):
        row=self.create('A','3',price='8')
        updated=write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':row['revision'],'values':{'quantity':'4'}},row['id'])
        self.assertEqual(updated['values']['code'],'A');self.assertEqual(updated['values']['price'],'8')
        with self.assertRaises(forms.TableError):write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':row['revision'],'values':{'quantity':'5'}},row['id'])

    def test_business_action_permission_cannot_be_borrowed_from_another_table_scope(self):
        from .role_access import save_scopes
        auxiliary = BusinessTable.objects.create(project=self.project, name='动作授权表', fields=[])
        role = AccessRole.objects.create(name='仅另一表可执行动作', permissions=['project.view','form.view','project.edit'])
        save_scopes(role, [{'projectId': self.project.pk, 'allForms': False, 'groups': [], 'tables': [auxiliary.pk]}])
        UserProjectRole.objects.create(user=self.editor, project=self.project, role=role)
        FormBehavior.objects.create(table=self.table, transitions={'submit': {'from': ['draft'], 'to': 'submitted', 'permission': 'project.edit'}})
        row = self.create('ACTION')
        self.client.force_login(self.editor)
        response = self.client.post(self.url(f'rows/{row["id"]}/actions/submit/'),
            {'revision': row['revision'], 'schemaRevision': 1}, content_type='application/json')
        self.assertEqual(response.status_code, 403, response.content)
        record = BusinessTableRow.objects.get(pk=row['id'])
        self.assertEqual(record.revision, row['revision'])

    def test_business_action_changes_state_and_locks_direct_edit(self):
        response=self.client.put(self.url('behavior/'),{'revision':0,'transitions':{'submit':{'from':['draft'],'to':'submitted','permission':'form.record.edit'}},'locked_states':['submitted']},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        row=self.create('A','3')
        response=self.client.post(self.url(f'rows/{row["id"]}/actions/submit/'),{'revision':row['revision'],'schemaRevision':1},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content);self.assertEqual(response.json()['row']['state'],'submitted')
        with self.assertRaises(ValidationError):write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':response.json()['row']['revision'],'values':{'quantity':'5'}},row['id'])
        self.assertEqual(RecordRevision.objects.filter(row_id_value=row['id']).count(),2)

    def test_approval_lock_applies_to_public_and_raw_writes(self):
        from pipecloud.models import WorkflowDefinition,WorkflowInstance
        row=self.create('A','3')
        definition=WorkflowDefinition.objects.create(table=self.table,name='审批',nodes=[])
        WorkflowInstance.objects.create(definition=definition,row_id=row['id'],starter=self.admin,title='审批',nodes=[],definition_version=1,status='approved')
        with self.assertRaises(ValidationError):write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':1,'values':{'quantity':'4'}},row['id'])
        with self.assertRaises(ValidationError):delete(self.project,self.editor,self.table.pk,row['id'],1)

    def test_query_rejects_arbitrary_lookups_and_formula_code(self):
        with self.assertRaises(ValidationError):query(self.ctx,self.table.pk,{'filter':{'field':'code__regex','op':'eq','value':'.*'}})
        response=self.client.put(self.url('behavior/'),{'revision':0,'formulas':{'total':"__import__('os').getcwd()"}},content_type='application/json')
        self.assertEqual(response.status_code,400)

    def test_existing_read_role_does_not_need_additional_permission_flags(self):
        user=get_user_model().objects.create_user('simple_reader')
        role=AccessRole.objects.create(name='仅查看表单',permissions=['form.view'])
        UserProjectRole.objects.create(user=user,project=self.project,role=role)
        self.create('A','2')
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.url()).status_code,200)
        legacy=f'/api/pipecloud/business-tables/{self.table.pk}/rows/?project_id={self.project.pk}'
        self.assertEqual(self.client.get(legacy).status_code,200)
