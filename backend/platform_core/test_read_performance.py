from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from pipecloud.models import AccessRole
from . import data, test_data as fixtures
from .models import RoleScopePolicy, RoleApplicationAccess
from .permissions import BASE_PERMISSIONS


class ReadPerformanceTests(TransactionTestCase):
    setUp = fixtures.CommonDataTests.setUp
    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage
        for table in BusinessTable.objects.all(): business_table_storage.drop_table(table)
        super().tearDown()

    def test_description_permission_queries_do_not_grow_per_code(self):
        role=AccessRole.objects.get(name=self.editor.username)
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[self.table.pk])
        role.permissions=['project.view','form.view'];role.save()
        with CaptureQueriesContext(connection) as small: data.describe(self.ctx,self.table)
        role.permissions=list(BASE_PERMISSIONS);role.save()
        with CaptureQueriesContext(connection) as large: payload=data.describe(self.ctx,self.table)
        print(f'PERF describe permissions: small={len(small)}, many={len(large)}')
        self.assertIn('form.view',payload['permissions'])
        self.assertLessEqual(len(large),len(small)+3)

    def test_unfiltered_page_counts_its_row_range_only_once(self):
        with CaptureQueriesContext(connection) as queries: result=data.query(self.adminctx,self.table.pk)
        counts=[item['sql'] for item in queries if 'COUNT(' in item['sql'].upper() and 'pipecloud_businesstablerow' in item['sql']]
        print(f'PERF page row COUNTs: {len(counts)}')
        self.assertEqual(result['total'],result['table']['rowCount'])
        self.assertEqual(len(counts),1)

    def test_filtered_total_does_not_replace_unfiltered_row_count(self):
        for code in ('A','B'):
            data.write(self.adminctx,self.table.pk,{'schemaRevision':self.table.revision,'values':{'code':code}})
        result=data.query(self.adminctx,self.table.pk,{'filter':{'field':'code','op':'eq','value':'A'}})
        self.assertEqual(result['total'],1)
        self.assertEqual(result['table']['rowCount'],2)

    def test_role_listing_uses_bounded_bulk_queries(self):
        from .preset_roles import ensure
        from .role_access import default_role,role_payload
        ensure();default_role()
        with CaptureQueriesContext(connection) as baseline: role_payload()
        for index in range(20):
            role=AccessRole.objects.create(name=f'Perf role {index}',permissions=['form.view'])
            RoleScopePolicy.objects.create(role=role)
            RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[self.table.pk])
        with CaptureQueriesContext(connection) as queries: result=role_payload()
        print(f'PERF role listing: {len(result)} roles, {len(queries)} SQL queries')
        self.assertEqual(len(queries),len(baseline))
        self.assertEqual(len([item for item in result if item['name'].startswith('Perf role')]),20)

    create = fixtures.CommonDataTests.create
    url = fixtures.CommonDataTests.url

    def test_runtime_reuse_invalidation_and_bounded_permissions(self):
        from .models import FormBehavior
        role = AccessRole.objects.get(name=self.editor.username)
        config = FormBehavior.objects.create(table=self.table, transitions={'go':{
            'permission':'form.record.edit','from':['draft'],'to':'approved'}})
        self.client.force_login(self.editor)
        with CaptureQueriesContext(connection) as small:
            self.client.get(self.url('capabilities/'))
        role.permissions = list(BASE_PERMISSIONS)
        role.save()
        with CaptureQueriesContext(connection) as large:
            result = self.client.get(self.url('capabilities/'))
        self.assertEqual(result.status_code,200)
        self.assertLessEqual(len(large),len(small)+2)
        self.assertLess(len(large),25)
        print(f'PERF capabilities: small={len(small)}, many={len(large)}')
        def page(stamp):
            r=self.client.post(self.url()+'&runtime='+stamp,{},content_type='application/json')
            self.assertEqual(r.status_code,200,r.content)
            return r.json()
        first=page('initial')
        self.assertEqual(first['capabilities']['actions'][0]['id'],'go')
        self.assertNotIn('capabilities',page(first['runtimeVersion']))
        config.revision+=1; config.save()
        updated=page(first['runtimeVersion'])
        self.assertIn('capabilities',updated)
        self.table.revision+=1
        self.table.save(update_fields=['revision'])
        updated=page(updated['runtimeVersion'])
        self.assertIn('capabilities',updated)
        role.permissions=['project.view','form.view'];role.save()
        self.assertEqual(page(updated['runtimeVersion'])['capabilities']['actions'],[])

    def test_delete_and_empty_queries_are_bounded(self):
        from .record_lifecycle import empty_and_disable, trash_summary
        self.client.force_login(self.editor)
        for recycle in (False,True):
            for count in (1,10):
                self.table.recycle_bin_enabled=recycle
                self.table.save()
                records=[self.create(str(i)) for i in range(count)]
                body={'schemaRevision':self.table.revision,'records':[
                    {'id':r['id'],'revision':r['revision']} for r in records]}
                with CaptureQueriesContext(connection) as queries:
                    response=self.client.post(self.url('batch-delete/'),body,content_type='application/json')
                self.assertEqual(response.status_code,200,response.content)
                print(f'PERF delete recycle={recycle} rows={count}: {len(queries)} SQL')
                if count==1: baseline=len(queries)
                self.assertLessEqual(len(queries),baseline+4)
                if recycle:
                    version=trash_summary(self.table)['version']
                    with CaptureQueriesContext(connection) as queries:
                        empty_and_disable(self.project,self.admin,self.table,version)
                    print(f'PERF empty rows={count}: {len(queries)} SQL')
                    if count==1: empty_baseline=len(queries)
                    self.assertLessEqual(len(queries),empty_baseline+4)

    def test_large_cleanup_rechecks_snapshot_in_worker(self):
        from . import jobs, trash_jobs, record_lifecycle as lifecycle
        from unittest.mock import patch
        from pipecloud.services.business_tables import describe
        self.table.recycle_bin_enabled=True
        self.table.save()
        row=self.create('A')
        lifecycle.delete(self.project,self.editor,self.table.pk,row['id'],1)
        url=f'/api/pipecloud/business-tables/{self.table.pk}/?project_id={self.project.pk}'
        def submit():
            body=dict(describe(self.table),recycleBinEnabled=False,emptyTrashVersion=lifecycle.trash_summary(self.table)['version'])
            with patch.object(trash_jobs,'LIMIT',0):
                res=self.client.patch(url,body,content_type='application/json')
            self.assertEqual(res.status_code,200,res.content)
            self.table.refresh_from_db()
            self.assertTrue(self.table.recycle_bin_enabled)
            return res.json()['cleanupJobId']
        def execute(job_id):
            job=jobs.claim()
            self.assertEqual(job.pk,job_id)
            jobs.execute(job.pk,job.lease_token)
            job.refresh_from_db()
            self.table.refresh_from_db()
            return job
        job_id=submit()
        row=self.create('B')
        lifecycle.delete(self.project,self.editor,self.table.pk,row['id'],1)
        self.assertEqual(execute(job_id).status,'failed')
        self.assertEqual(lifecycle.trash_summary(self.table)['count'],2)
        job=execute(submit())
        self.assertEqual(job.status,'succeeded',job.error)
        self.assertFalse(self.table.recycle_bin_enabled)
        self.assertEqual(lifecycle.trash_summary(self.table)['count'],0)

    def test_batch_grants_bounded_and_receipt_scoped(self):
        from pipecloud.models import UserProjectRole
        role=AccessRole.objects.get(name=self.editor.username)
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[self.table.pk])
        def batch(prefix,count):
            with CaptureQueriesContext(connection) as queries:
                result=data.batch(self.ctx,self.table.pk,{'schemaRevision':self.table.revision,
                    'records':[{'values':{'code':f'{prefix}{i}'}} for i in range(count)]})
            reads=sum('userprojectrole' in q['sql'].lower() for q in queries)
            return result,reads
        _,small=batch('a',1)
        rows,large=batch('b',20)
        self.assertTrue(rows[0]['values'])
        self.assertEqual(large,small)
        role.permissions=['project.view','form.record.create']
        role.save()
        view=AccessRole.objects.create(name='other forms',permissions=['form.view'])
        RoleScopePolicy.objects.create(role=view)
        RoleApplicationAccess.objects.create(role=view,project=self.project,tables=[])
        UserProjectRole.objects.create(user=self.editor,project=self.project,role=view)
        self.assertEqual(batch('c',1)[0][0]['values'],{})

    def test_real_cleanup_threshold_revoke_and_second_chunk_rollback(self):
        from . import jobs, trash_jobs, record_lifecycle as lifecycle
        from unittest.mock import patch
        from pipecloud.services import business_table_storage as storage
        role=AccessRole.objects.get(name=self.editor.username)
        role.permissions=[*role.permissions,'form.design']
        role.save()
        self.table.recycle_bin_enabled=True
        self.table.save()
        for size in (500,1):
            rows=data.batch(self.ctx,self.table.pk,{'schemaRevision':self.table.revision,
                'records':[{'values':{'code':f'{size}-{i}'}} for i in range(size)]})
            lifecycle.delete_many(self.project,self.editor,self.table.pk,rows)
            self.assertEqual(trash_jobs.large(self.table),size==1)
        version=lifecycle.trash_summary(self.table)['version']
        def run(revoke=False):
            trash_jobs.enqueue(self.project,self.editor,self.table,version)
            if revoke:
                role.permissions.remove('form.record.delete')
                role.save()
            job=jobs.claim()
            jobs.execute(job.pk,job.lease_token)
            job.refresh_from_db()
            self.table.refresh_from_db()
            return job.status
        self.assertEqual(run(True),'failed')
        role.permissions.append('form.record.delete')
        role.save()
        original=storage.delete_rows
        def fail_last(table,ids):
            if len(ids)==1: raise RuntimeError('second chunk failed')
            original(table,ids)
        with patch.object(storage,'delete_rows',side_effect=fail_last) as delete:
            self.assertEqual(run(),'failed')
            self.assertEqual(delete.call_count,2)
        self.assertTrue(self.table.recycle_bin_enabled)
        self.assertEqual(lifecycle.trash_summary(self.table),{'count':501,'version':version})
        self.assertEqual(run(),'succeeded')
        self.assertFalse(self.table.recycle_bin_enabled)
        self.assertEqual(lifecycle.trash_summary(self.table)['count'],0)

    def test_import_permissions_are_checked_on_the_target_table(self):
        from django.core.exceptions import PermissionDenied
        from .context import Context
        from .imports import require_import
        role=AccessRole.objects.get(name=self.editor.username)
        RoleScopePolicy.objects.create(role=role)
        scope=RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[])
        ctx=Context(self.editor,self.project)
        with self.assertRaises(PermissionDenied):
            require_import(ctx,self.table,'update')
        scope.tables=[self.table.pk]
        scope.save()
        require_import(ctx,self.table,'update')
        role.permissions.remove('form.record.edit')
        role.save()
        with self.assertRaises(PermissionDenied):
            require_import(ctx,self.table,'update')
        require_import(ctx,self.table,'error')

    def test_grants_end_with_read_even_after_exception(self):
        from .role_access import permission_read, allows
        role=AccessRole.objects.get(name=self.editor.username)
        with CaptureQueriesContext(connection) as queries:
            with self.assertRaises(RuntimeError):
                with permission_read():
                    for _ in range(10):
                        with permission_read():
                            self.assertTrue(allows(self.editor,self.project,'form.view',self.table))
                    self.assertFalse(allows(self.editor,self.other,'form.view',self.table))
                    self.assertFalse(allows(self.outsider,self.project,'form.view',self.table))
                    raise RuntimeError('interrupt')
        self.assertEqual(sum('userprojectrole' in q['sql'].lower() for q in queries),3)
        role.permissions=[]
        role.save()
        with permission_read():
            self.assertFalse(allows(self.editor,self.project,'form.view',self.table))
