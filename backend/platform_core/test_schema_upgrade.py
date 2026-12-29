from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .data import DataContext,write,batch
from . import schema_upgrade as service
from .models import FormBehavior


class SchemaUpgradeTests(TransactionTestCase):
    def setUp(self):
        self.actor=get_user_model().objects.create_superuser('schema_admin','','Test-password-849372')
        self.project=Project.objects.create(project_name='结构升级')
        self.ctx=DataContext(self.actor,self.project)
        self.table=forms.save_definition(self.project,{'name':'订单','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]})
        self.row=write(self.ctx,self.table.pk,{'schemaRevision':1,'values':{'code':'A'}})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def plan(self):
        return service.propose(self.ctx,self.table.pk,{'revision':1,'fields':[{'key':'amount','label':'金额','type':'money'}],'defaults':{'amount':'2.30'}})

    def seed(self,count):
        batch(self.ctx,self.table.pk,{'schemaRevision':1,'records':[
            {'values':{'code':f'row-{index}'}} for index in range(count)]})

    def row_updates(self,queries):
        return [item for item in queries if item['sql'].startswith('UPDATE `pipecloud_businesstablerow`')]

    def test_clear_only_after_confirmed_upgrade(self):
        from .record_lifecycle import delete, trash_summary
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        delete(self.project,self.actor,self.table.pk,self.row['id'],self.row['revision'])
        summary = trash_summary(self.table)
        fields = [*self.table.fields,{'key':'note','label':'备注','type':'text'}]
        plan = service.propose(self.ctx,self.table.pk,{'revision':1,'definition':{
            'name':'订单','fields':fields,'recycleBinEnabled':False,'emptyTrashVersion':summary['version']},
            'defaults':{'note':'备注'}})
        self.assertEqual(trash_summary(self.table),summary)
        service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db()
        self.assertFalse(self.table.recycle_bin_enabled)
        self.assertEqual(trash_summary(self.table)['count'],0)

    def test_atomic_backfill_batches_record_updates_and_keeps_audit(self):
        from .models import RecordRevision
        self.seed(99);plan=self.plan()
        with CaptureQueriesContext(connection) as queries:
            service.apply(self.ctx,self.table.pk,plan.pk)
        plan.refresh_from_db();self.table.refresh_from_db()
        self.assertEqual(plan.processed,100)
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),100)
        self.assertEqual(set(self.table.rows.values_list('revision',flat=True)),{2})
        self.assertEqual(RecordRevision.objects.filter(table_id_value=self.table.pk,action='updated').count(),100)
        self.assertEqual(storage.table_model(self.table).objects.filter(amount='2.30').count(),100)
        print(f'atomic schema backfill: queries={len(queries)}, row UPDATEs={len(self.row_updates(queries))}')
        self.assertLessEqual(len(self.row_updates(queries)),2)

    def test_job_backfill_batches_record_updates_and_persists_checkpoint(self):
        from . import jobs
        self.seed(99);plan=self.plan()
        task=service.enqueue(self.ctx,self.table.pk,plan.pk);claimed=jobs.claim()
        self.assertEqual(task.pk,claimed.pk)
        with CaptureQueriesContext(connection) as queries:
            jobs.execute(claimed.pk,claimed.lease_token)
        task.refresh_from_db();plan.refresh_from_db()
        self.assertEqual(task.status,'succeeded',task.error)
        self.assertEqual(plan.processed,100)
        self.assertEqual(plan.last_row_id,self.table.rows.order_by('-pk').first().pk)
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),100)
        print(f'job schema backfill: queries={len(queries)}, row UPDATEs={len(self.row_updates(queries))}')
        self.assertLessEqual(len(self.row_updates(queries)),2)

    def test_preview_does_not_change_schema_and_repeat_apply_is_noop(self):
        plan=self.plan();self.table.refresh_from_db();self.assertEqual(self.table.revision,1)
        self.assertEqual(plan.before['rows'],1)
        completed=service.apply(self.ctx,self.table.pk,plan.pk)
        self.assertEqual(completed.status,'completed')
        self.table.refresh_from_db();row=self.table.rows.get()
        self.assertEqual(row.values['amount'],'2.30')
        self.assertEqual(storage.table_model(self.table).objects.get().amount.__str__(),'2.30')
        service.apply(self.ctx,self.table.pk,plan.pk);row.refresh_from_db();self.assertEqual(row.revision,2)

    def test_partial_ddl_can_resume_without_duplicate_columns(self):
        plan=self.plan();original=storage.sync_structure
        def partial(table,old):original(table,old);raise RuntimeError('模拟 DDL 后进程失败')
        with patch('platform_core.schema_upgrade.storage.sync_structure',side_effect=partial),self.assertRaises(RuntimeError):service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db();self.assertTrue(self.table.schema_busy)
        self.assertEqual(service.apply(self.ctx,self.table.pk,plan.pk).status,'completed')
        self.table.refresh_from_db();self.assertFalse(self.table.schema_busy)

    def test_backfill_failure_keeps_schema_but_rolls_back_all_data_then_resumes(self):
        plan=self.plan();original=batch
        def fail_after_write(*args,**kwargs):
            original(*args,**kwargs)
            raise ValidationError('业务规则拒绝')
        with patch('platform_core.schema_upgrade.batch',side_effect=fail_after_write),self.assertRaises(ValidationError):service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db();self.assertEqual(len(self.table.fields),2)
        self.assertNotIn('amount',self.table.rows.get().values)
        self.assertEqual(self.table.rows.get().revision,1)
        self.assertIsNone(storage.table_model(self.table).objects.get().amount)
        self.assertEqual(service.apply(self.ctx,self.table.pk,plan.pk).status,'completed')

    def test_atomic_later_batch_failure_rolls_back_prior_batches(self):
        from .models import RecordRevision
        self.seed(400);plan=self.plan();original=batch;calls=0
        def fail_second_batch(*args,**kwargs):
            nonlocal calls
            calls+=1
            result=original(*args,**kwargs)
            if calls==2:raise ValidationError('Late second batch failure')
            return result
        with patch('platform_core.schema_upgrade.batch',side_effect=fail_second_batch),self.assertRaises(ValidationError):
            service.apply(self.ctx,self.table.pk,plan.pk)
        plan.refresh_from_db();self.table.refresh_from_db()
        self.assertEqual(calls,2)
        self.assertEqual(plan.processed,0)
        self.assertEqual(plan.status,'failed')
        self.assertEqual(set(self.table.rows.values_list('revision',flat=True)),{1})
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),0)
        self.assertEqual(RecordRevision.objects.filter(table_id_value=self.table.pk,action='updated').count(),0)
        self.assertEqual(storage.table_model(self.table).objects.filter(amount__isnull=True).count(),401)
        service.apply(self.ctx,self.table.pk,plan.pk)
        plan.refresh_from_db()
        self.assertEqual(plan.status,'completed')
        self.assertEqual(plan.processed,401)
        self.assertEqual(set(self.table.rows.values_list('revision',flat=True)),{2})

    def test_conflicting_structure_is_never_overwritten(self):
        plan=self.plan()
        forms.save_definition(self.project,{'name':'新表名','fields':self.table.fields,'revision':1},self.table.pk)
        with self.assertRaises(ValidationError):service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db();self.assertEqual(self.table.name,'新表名')

    def test_required_or_destructive_plan_is_rejected(self):
        for field in [{'key':'code','label':'覆盖','type':'text'},{'key':'other','label':'必填','type':'text','required':True}]:
            with self.assertRaises((ValidationError,forms.TableError)):service.propose(self.ctx,self.table.pk,{'revision':1,'fields':[field]})

    def test_combined_design_is_previewed_without_writes_then_applied_together(self):
        row=self.table.rows.get()
        write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':row.revision,'values':{'code':'42'}},row.pk)
        code={**self.table.fields[0],'label':'原编号','layout':{'span':12}}
        fields=[{'key':'number','label':'整数编号','type':'integer'},code,{'key':'flag','label':'已检查','type':'boolean'}]
        plan=service.propose(self.ctx,self.table.pk,{'revision':1,'definition':{'name':'订单新版','fields':fields},'copy_from':{'number':'code'},'defaults':{'flag':False}})
        self.table.refresh_from_db()
        self.assertEqual(self.table.name,'订单')
        self.assertEqual(self.table.revision,1)
        self.assertEqual(len(self.table.fields),1)
        self.assertEqual(service.payload(plan)['name'],'订单新版')
        service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db();row.refresh_from_db()
        self.assertEqual(self.table.name,'订单新版')
        self.assertEqual([field['key'] for field in self.table.fields],['number','code','flag'])
        self.assertEqual(self.table.fields[1]['layout'],{'span':12})
        self.assertEqual(row.values['code'],'42')
        self.assertEqual(str(row.values['number']),'42')
        self.assertIs(row.values['flag'],False)
        self.assertEqual(storage.table_model(self.table).objects.get().number,42)
        service.apply(self.ctx,self.table.pk,plan.pk);row.refresh_from_db()
        self.assertEqual(row.revision,3)

    def test_combined_design_rejects_changes_to_stored_field_type(self):
        fields=[{**self.table.fields[0],'type':'integer'},{'key':'note','label':'备注','type':'text'}]
        with self.assertRaises(forms.TableError):
            service.propose(self.ctx,self.table.pk,{'revision':1,'definition':{'name':'新版','fields':fields},'defaults':{'note':'备注'}})
        self.table.refresh_from_db()
        self.assertEqual(self.table.revision,1)
        self.assertFalse(service.SchemaUpgrade.objects.exists())

    def test_combined_design_rechecks_name_conflict_before_execution(self):
        fields=[*self.table.fields,{'key':'note','label':'备注','type':'text'}]
        plan=service.propose(self.ctx,self.table.pk,{'revision':1,'definition':{'name':'重复名称','fields':fields},'defaults':{'note':'新'}})
        forms.save_definition(self.project,{'name':'重复名称','fields':self.table.fields})
        with self.assertRaises(forms.TableError):service.apply(self.ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db()
        self.assertEqual(self.table.name,'订单')
        self.assertEqual(self.table.revision,1)

    def test_design_permission_alone_cannot_backfill(self):
        from pipecloud.models import AccessRole,UserProjectRole
        user=get_user_model().objects.create_user('design_only')
        role=AccessRole.objects.create(name='仅设计',permissions=['project.view','form.design'])
        UserProjectRole.objects.create(user=user,project=self.project,role=role)
        self.client.force_login(user)
        url=f'/api/pipecloud/platform/data/tables/{self.table.pk}/upgrades/?project_id={self.project.pk}'
        response=self.client.post(url,{'revision':1,'definition':{'name':'订单','fields':[*self.table.fields,{'key':'note','label':'备注','type':'text'}]},'defaults':{'note':'新'}},content_type='application/json')
        self.assertEqual(response.status_code,403,response.content)
        self.assertFalse(service.SchemaUpgrade.objects.exists())

    def test_http_preview_apply_and_permission_boundaries(self):
        from pipecloud.models import AccessRole,UserProjectRole
        user=get_user_model().objects.create_user('schema_viewer')
        role=AccessRole.objects.create(name='只读结构',permissions=['form.view'])
        UserProjectRole.objects.create(user=user,project=self.project,role=role)
        url=f'/api/pipecloud/platform/data/tables/{self.table.pk}/upgrades/?project_id={self.project.pk}'
        self.client.force_login(user);self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.actor)
        response=self.client.post(url,{'revision':1,'fields':[{'key':'note','label':'备注','type':'text'}]},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        pk=response.json()['plan']['id']
        response=self.client.post(url.replace('/upgrades/',f'/upgrades/{pk}/apply/'),{},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json()['plan']['status'],'completed')

    def test_conversion_preserves_source_and_rejects_invalid_values_before_ddl(self):
        body={'revision':1,'fields':[{'key':'number','label':'转换整数','type':'integer'}],'copy_from':{'number':'code'}}
        with self.assertRaises(ValidationError):service.propose(self.ctx,self.table.pk,body)
        self.table.refresh_from_db();self.assertEqual(self.table.revision,1)
        row=self.table.rows.get()
        write(self.ctx,self.table.pk,{'schemaRevision':1,'revision':row.revision,'values':{'code':'42'}},row.pk)
        plan=service.propose(self.ctx,self.table.pk,body)
        service.apply(self.ctx,self.table.pk,plan.pk)
        row=self.table.rows.get();self.assertEqual(row.values['code'],'42');self.assertEqual(str(row.values['number']),'42')
        self.table.refresh_from_db();self.assertEqual(storage.table_model(self.table).objects.get().number,42)

    def test_large_backfill_commits_batches_then_resumes_without_rewriting(self):
        from . import jobs
        from .context import Context
        self.seed(500)
        plan=service.propose(self.ctx,self.table.pk,{'revision':1,'definition':{'name':'大表新版','fields':[*self.table.fields,{'key':'amount','label':'金额','type':'money'}]},'defaults':{'amount':'2.30'}})
        first=service.enqueue(self.ctx,self.table.pk,plan.pk)
        self.assertEqual(service.enqueue(self.ctx,self.table.pk,plan.pk).pk,first.pk)
        claimed=jobs.claim();self.assertEqual(first.pk,claimed.pk)
        original=batch;calls=0
        def fail_second_batch(*args,**kwargs):
            nonlocal calls
            calls+=1
            if calls==2:
                original(*args,**kwargs)
                raise ValidationError('第二批失败')
            return original(*args,**kwargs)
        with patch('platform_core.schema_upgrade.batch',side_effect=fail_second_batch):jobs.execute(claimed.pk,claimed.lease_token)
        first.refresh_from_db();plan.refresh_from_db()
        self.assertEqual(first.status,'failed');self.assertEqual(plan.processed,100)
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),100)
        second=jobs.retry(Context(self.actor,self.project),first.pk)
        claimed=jobs.claim();self.assertEqual(second.pk,claimed.pk)
        jobs.execute(claimed.pk,claimed.lease_token)
        second.refresh_from_db();plan.refresh_from_db();self.table.refresh_from_db()
        self.assertEqual(second.status,'succeeded',second.error)
        self.assertEqual(self.table.name,'大表新版')
        self.assertEqual(plan.status,'completed');self.assertEqual(plan.processed,501)
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),501)
        self.assertEqual(set(self.table.rows.values_list('revision',flat=True)),{2})
        self.assertEqual(storage.table_model(self.table).objects.filter(amount='2.30').count(),501)

    def test_job_cancel_resumes_from_committed_batch_and_keeps_nonempty_values(self):
        from . import jobs
        from .context import Context
        self.seed(200);plan=self.plan()
        first=service.enqueue(self.ctx,self.table.pk,plan.pk);claimed=jobs.claim()
        original=jobs.JobContext.checkpoint;calls=0
        def cancel_after_first_batch(job,*args,**kwargs):
            nonlocal calls
            calls+=1
            if calls==2:jobs.cancel(Context(self.actor,self.project),first.pk)
            return original(job,*args,**kwargs)
        with patch.object(jobs.JobContext,'checkpoint',cancel_after_first_batch):
            jobs.execute(claimed.pk,claimed.lease_token)
        first.refresh_from_db();plan.refresh_from_db();self.table.refresh_from_db()
        self.assertEqual(first.status,'cancelled')
        self.assertEqual(plan.processed,100)
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),100)
        pending=self.table.rows.filter(pk__gt=plan.last_row_id).order_by('pk').first()
        write(self.ctx,self.table.pk,{'schemaRevision':2,'revision':pending.revision,'values':{'amount':'9.99'}},pending.pk)
        retry=jobs.retry(Context(self.actor,self.project),first.pk);claimed=jobs.claim()
        self.assertEqual(retry.pk,claimed.pk)
        jobs.execute(claimed.pk,claimed.lease_token)
        retry.refresh_from_db();plan.refresh_from_db();pending.refresh_from_db()
        self.assertEqual(retry.status,'succeeded',retry.error)
        self.assertEqual(plan.processed,201)
        self.assertEqual(plan.last_row_id,self.table.rows.order_by('-pk').first().pk)
        self.assertEqual(pending.values['amount'],'9.99')
        self.assertEqual(self.table.rows.filter(values__amount='2.30').count(),200)
        self.assertEqual(set(self.table.rows.values_list('revision',flat=True)),{2})
