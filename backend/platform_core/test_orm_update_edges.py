"""Independent contract checks for the public batch update and import paths."""
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TransactionTestCase

from pipecloud.models import (Project, BusinessTable, WorkflowDefinition, WorkflowInstance,
                             BusinessTableKey, BusinessTableLink, AccessRole, UserProjectRole)
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .data import DataContext, batch, write
from . import imports, master_detail
from .models import FormShare, RecordRevision, Event, RoleScopePolicy, RoleApplicationAccess
from .registry import Plugin


class UpdateEdgeTests(TransactionTestCase):
    def setUp(self):
        self.actor=get_user_model().objects.create_superuser('update_edge_owner')
        self.project=Project.objects.create(project_name='update edge tests')
        self.ctx=DataContext(self.actor,self.project,'edge.test')
        self.table=forms.save_definition(self.project,{'name':'Items','fields':[
            {'key':'code','label':'Code','type':'text','required':True,'unique':True},
            {'key':'amount','label':'Amount','type':'integer'},
        ]})
        self.first=write(self.ctx,self.table.pk,{'schemaRevision':1,'values':{'code':'A','amount':1}})
        self.second=write(self.ctx,self.table.pk,{'schemaRevision':1,'values':{'code':'B','amount':2}})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def update(self,records,context=None,table=None):
        table=table or self.table
        return batch(context or self.ctx,table.pk,{'schemaRevision':table.revision,'records':records})

    def entry(self,row,**values):
        return {'id':row['id'],'revision':row['revision'],'values':values}

    def persisted(self):
        return list(self.table.rows.order_by('id').values_list('revision','values'))

    def test_stale_later_version_rolls_back_all_writes_and_audit(self):
        before=self.persisted();audits=RecordRevision.objects.count();events=Event.objects.count()
        with self.assertRaises(forms.TableError):
            self.update([self.entry(self.first,amount=3),{**self.entry(self.second,amount=4),'revision':0}])
        self.assertEqual(self.persisted(),before)
        self.assertEqual(RecordRevision.objects.count(),audits)
        self.assertEqual(Event.objects.count(),events)
        self.assertEqual(list(storage.table_model(self.table).objects.order_by('id').values_list('amount',flat=True)),[1,2])

    def test_approval_locked_later_row_rolls_back_first_row(self):
        definition=WorkflowDefinition.objects.create(table=self.table,name='lock')
        WorkflowInstance.objects.create(definition=definition,row_id=self.second['id'],starter=self.actor,
            title='locked',nodes=[],definition_version=1,status='approved')
        before=self.persisted()
        with self.assertRaises(ValidationError):
            self.update([self.entry(self.first,amount=3),self.entry(self.second,amount=4)])
        self.assertEqual(self.persisted(),before)

    def test_unique_key_changes_keep_sequential_release_order(self):
        rows=self.update([self.entry(self.first,code='C'),self.entry(self.second,code='A')])
        self.assertEqual([row['values']['code'] for row in rows],['C','A'])
        self.assertEqual(dict(BusinessTableKey.objects.filter(table=self.table).values_list('value','row_id')),
                         {'C':self.first['id'],'A':self.second['id']})
        before=self.persisted()
        with self.assertRaises(forms.TableError):
            self.update([{'id':self.first['id'],'revision':2,'values':{'code':'A'}},
                         {'id':self.second['id'],'revision':2,'values':{'code':'D'}}])
        self.assertEqual(self.persisted(),before)

    def test_duplicate_row_ids_keep_revision_chain(self):
        rows=self.update([self.entry(self.first,amount=7),
                          {'id':self.first['id'],'revision':2,'values':{'amount':8}}])
        self.assertEqual([row['revision'] for row in rows],[2,3])
        self.assertEqual([row['values']['amount'] for row in rows],['7','8'])

    def test_unmarked_hook_sees_prior_updates_and_failure_rolls_back(self):
        def validate(context,table,values,previous,row,operation):
            if row.pk==self.second['id']:
                first=table.rows.get(pk=self.first['id'])
                if first.values['amount']=='7':raise ValidationError('Prior update visible')
        plugin=Plugin('edge_hook',record_hooks=('plugins.edge_hook.validate',))
        before=self.persisted()
        with patch('platform_core.record_rules.installed',return_value=(plugin,)), \
                patch('platform_core.record_rules.import_string',return_value=validate),self.assertRaises(ValidationError):
            self.update([self.entry(self.first,amount=7),self.entry(self.second,amount=8)])
        self.assertEqual(self.persisted(),before)

    def test_readonly_shared_form_cannot_be_updated(self):
        consumer=Project.objects.create(project_name='read-only consumer')
        FormShare.objects.create(table=self.table,project=consumer,mode='read',actor=self.actor)
        before=self.persisted()
        with self.assertRaises(PermissionDenied):
            self.update([self.entry(self.first,amount=9)],DataContext(self.actor,consumer))
        self.assertEqual(self.persisted(),before)

    def test_role_with_edit_code_cannot_update_form_outside_scope(self):
        actor=get_user_model().objects.create_user('update_edge_scoped')
        role=AccessRole.objects.create(name='update edge scoped',permissions=['form.view','form.record.edit'])
        UserProjectRole.objects.create(user=actor,project=self.project,role=role)
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.project,all_forms=False,tables=[])
        before=self.persisted()
        with self.assertRaises(PermissionDenied):
            self.update([self.entry(self.first,amount=9)],DataContext(actor,self.project))
        self.assertEqual(self.persisted(),before)

    def test_late_mirror_failure_rolls_back_records_and_audit(self):
        original=storage.update_rows
        def fail(table,rows):
            original(table,rows)
            raise RuntimeError('mirror late failure')
        before=self.persisted();audits=RecordRevision.objects.count();events=Event.objects.count()
        with patch.object(storage,'update_rows',fail),self.assertRaises(RuntimeError):
            self.update([self.entry(self.first,amount=7),self.entry(self.second,amount=8)])
        self.assertEqual(self.persisted(),before)
        self.assertEqual(list(storage.table_model(self.table).objects.order_by('id').values_list('amount',flat=True)),[1,2])
        self.assertEqual(RecordRevision.objects.count(),audits)
        self.assertEqual(Event.objects.count(),events)

    def test_shared_write_revocation_inside_hook_is_rechecked(self):
        consumer=Project.objects.create(project_name='write consumer')
        share=FormShare.objects.create(table=self.table,project=consumer,mode='write',actor=self.actor)
        def validate(context,table,values,previous,row,operation):
            if row.pk==self.first['id']:FormShare.objects.filter(pk=share.pk).update(mode='read')
        plugin=Plugin('edge_hook',record_hooks=('plugins.edge_hook.validate',))
        before=self.persisted()
        with patch('platform_core.record_rules.installed',return_value=(plugin,)), \
                patch('platform_core.record_rules.import_string',return_value=validate),self.assertRaises(PermissionDenied):
            self.update([self.entry(self.first,amount=7),self.entry(self.second,amount=8)],DataContext(self.actor,consumer))
        self.assertEqual(self.persisted(),before)
        share.refresh_from_db();self.assertEqual(share.mode,'write')

    def test_missing_later_reference_rolls_back_prior_reference_change(self):
        child=forms.save_definition(self.project,{'name':'Child','fields':[
            {'key':'code','label':'Code','type':'text','required':True,'unique':True},
            {'key':'parent','label':'Parent','type':'text','reference':{'table':f'custom:{self.table.pk}','field':'code'}},
        ]})
        one=write(self.ctx,child.pk,{'schemaRevision':1,'values':{'code':'C1','parent':'A'}})
        two=write(self.ctx,child.pk,{'schemaRevision':1,'values':{'code':'C2','parent':'B'}})
        with self.assertRaises(forms.TableError):
            self.update([self.entry(one,parent='B'),self.entry(two,parent='missing')],table=child)
        self.assertEqual(list(child.rows.order_by('id').values_list('values__parent',flat=True)),['A','B'])
        self.assertEqual(dict(BusinessTableLink.objects.filter(source__table=child).values_list('source_id','target_id')),
                         {one['id']:self.first['id'],two['id']:self.second['id']})
        with self.assertRaises(forms.TableError):
            self.update([self.entry(self.first,code='renamed')])

    def test_mixed_create_update_preserves_order(self):
        rows=self.update([self.entry(self.first,amount=5),{'values':{'code':'C','amount':6}},self.entry(self.second,amount=7)])
        self.assertEqual([row['values']['code'] for row in rows],['A','C','B'])
        self.assertEqual([row['values']['amount'] for row in rows],['5','6','7'])

    def test_import_failed_fast_batch_retains_row_errors_and_partial_success(self):
        ctx=SimpleNamespace(user=self.actor,project=self.project)
        plan={'table_id':self.table.pk,'schema_revision':1,'mapping':{'code':'code','amount':'amount'},'key':'code','mode':'update'}
        result=imports.apply(ctx,plan,records=[(2,{'code':'A','amount':9}),(3,{'code':'B','amount':'invalid'})])
        self.assertEqual((result['created'],result['updated']), (0,1))
        self.assertEqual([item['row'] for item in result['errors']],[3])
        self.assertEqual([item[1]['amount'] for item in self.persisted()],['9','2'])

    def test_master_change_rolls_back_when_later_detail_is_stale(self):
        child=forms.save_definition(self.project,{'name':'Master detail','fields':[
            {'key':'code','label':'Code','type':'text','required':True,'unique':True},
            {'key':'parent','label':'Parent','type':'text','reference':{'table':f'custom:{self.table.pk}','field':'code'}},
            {'key':'amount','label':'Amount','type':'integer'},
        ]})
        one=write(self.ctx,child.pk,{'schemaRevision':1,'values':{'code':'D1','parent':'A','amount':1}})
        two=write(self.ctx,child.pk,{'schemaRevision':1,'values':{'code':'D2','parent':'A','amount':2}})
        before=self.persisted()
        with self.assertRaises(forms.TableError):
            master_detail.save(self.ctx,self.table.pk,{'master':{**self.entry(self.first,amount=9),'schemaRevision':1},
                'details':[{'table_id':child.pk,'field':'parent','schemaRevision':1,'records':[
                    self.entry(one,amount=7),{**self.entry(two,amount=8),'revision':0}]}]})
        self.assertEqual(self.persisted(),before)
        self.assertEqual(list(child.rows.order_by('id').values_list('values__amount',flat=True)),['1','2'])
