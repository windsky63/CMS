"""Regressions for bounded reads, event progress and short application locks."""
import io
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.files.base import ContentFile
from django.db import connection, transaction, close_old_connections
from django.test import TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from pipecloud.models import BusinessTable, BusinessTableRow, Project, AccessRole
from pipecloud.services import business_table_storage as storage
from . import test_data as fixtures, files, events, imports, data
from .context import Context
from .models import Event, Delivery, StoredFile, FileReference
from .file_listing import page_policy
from .record_context import mutation


class StabilityTests(TransactionTestCase):
    setUp=fixtures.CommonDataTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def test_csv_stops_reading_when_row_limit_is_reached(self):
        content=b'Code\n'+(b'x'*200+b'\n')*2000
        class Observed(io.BytesIO):
            consumed=0
            def read(self,size=-1):
                if size<0:raise AssertionError('unbounded read')
                result=super().read(size);self.consumed+=len(result);return result
            def read1(self,size=-1):
                result=super().read1(size);self.consumed+=len(result);return result
        stream=Observed(content)
        with patch.object(files,'download',return_value=(SimpleNamespace(name='large.csv'),stream)):
            with self.assertRaisesMessage(ValidationError,'最多 2 行'):imports.read(Context(self.admin,self.project),1,1,2)
        self.assertLess(stream.consumed,len(content)//2)

    def test_disabled_subscribers_do_not_starve_active_deliveries(self):
        inactive=Event.objects.create(name='review.inactive',payload={})
        Delivery.objects.bulk_create([Delivery(event=inactive,subscriber=f'off.{i}') for i in range(100)])
        active=Event.objects.create(name='review.active',payload={})
        delivery=Delivery.objects.create(event=active,subscriber='active');calls=[]
        with patch.object(events,'_handlers',{'review.active':{'active':lambda **kw:calls.append(1)}}):
            self.assertEqual(events.process(),1)
        self.assertEqual(calls,[1]);delivery.refresh_from_db();self.assertEqual(delivery.status,'done')
        self.assertEqual(Delivery.objects.filter(event=inactive,status='pending').count(),100)

    def test_file_page_does_not_materialize_referenced_records(self):
        item=StoredFile.objects.create(project=self.project,name='shared.txt',created_by=self.admin)
        BusinessTableRow.objects.bulk_create([BusinessTableRow(table=self.table,values={'code':'x'*1000}) for _ in range(300)])
        ids=BusinessTableRow.objects.filter(table=self.table).values_list('pk',flat=True)
        FileReference.objects.bulk_create([FileReference(file=item,row_id=pk,field='document') for pk in ids])
        with CaptureQueriesContext(connection) as captured:
            policy=page_policy(Context(self.admin,self.project),[item]);actions=policy(item)
        self.assertTrue(actions['can_replace']);self.assertFalse(actions['can_delete'])
        self.assertFalse(hasattr(item,'_page_references'))
        self.assertFalse(any('"values"' in entry['sql'] or '`values`' in entry['sql'] for entry in captured))

    def test_storage_copy_does_not_hold_application_lock(self):
        def acquire():
            close_old_connections()
            try:
                with transaction.atomic():Project.objects.select_for_update(nowait=True).get(pk=self.project.pk)
                return True
            finally:connection.close()
        def save(*args):
            with ThreadPoolExecutor(max_workers=1) as pool:self.assertTrue(pool.submit(acquire).result(timeout=10))
            return 'staged-review-file'
        with patch.object(files,'storage',return_value=SimpleNamespace(save=save,delete=lambda key:None)):
            files.upload(Context(self.admin,self.project),ContentFile(b'data',name='test.txt'))

    def test_file_page_keeps_state_locks_and_action_context(self):
        from .models import FormBehavior,RecordMetadata
        from django.utils import timezone
        item=StoredFile.objects.create(project=self.project,name='locked.txt',created_by=self.admin)
        row=BusinessTableRow.objects.create(table=self.table,values={'code':'locked'})
        FileReference.objects.create(file=item,row=row,field='document')
        FormBehavior.objects.create(table=self.table,locked_states=['draft'])
        ctx=Context(self.admin,self.project)
        self.assertFalse(page_policy(ctx,[item])(item)['can_replace'])
        with mutation(self.admin,self.project,action='approved-action'):
            self.assertTrue(page_policy(ctx,[item])(item)['can_replace'])
        RecordMetadata.objects.create(row=row,deleted_at=timezone.now())
        with mutation(self.admin,self.project,action='approved-action'):
            self.assertFalse(page_policy(ctx,[item])(item)['can_replace'])

    def test_upload_rechecks_permissions_after_copy_and_removes_staged_file(self):
        role=AccessRole.objects.get(name=self.editor.username);role.permissions+=['project.edit'];role.save()
        with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory):
            target=files.storage();save=target.save
            def revoke(*args):
                key=save(*args);role.permissions=[];role.save();return key
            with patch.object(files,'storage',return_value=target),patch.object(target,'save',side_effect=revoke):
                with self.assertRaises(PermissionDenied):files.upload(Context(self.editor,self.project),ContentFile(b'data',name='test.txt'))
            self.assertFalse(StoredFile.objects.exists())
            from pathlib import Path
            self.assertFalse(any(path.is_file() for path in Path(directory).rglob('*')))

    def test_file_page_preserves_workflow_locks_and_server_bypass(self):
        from pipecloud.models import WorkflowDefinition,WorkflowInstance
        item=StoredFile.objects.create(project=self.project,name='workflow.txt',created_by=self.admin)
        row=BusinessTableRow.objects.create(table=self.table,values={'code':'workflow'})
        FileReference.objects.create(file=item,row=row,field='document')
        definition=WorkflowDefinition.objects.create(table=self.table,name='Review')
        WorkflowInstance.objects.create(definition=definition,row=row,starter=self.admin,title='Review',definition_version=1)
        ctx=Context(self.admin,self.project)
        self.assertFalse(page_policy(ctx,[item])(item)['can_replace'])
        with mutation(self.admin,self.project,workflow_rows=[row.pk]):
            self.assertTrue(page_policy(ctx,[item])(item)['can_replace'])

    def test_light_catalog_preserves_permissions_without_counting_records(self):
        from pipecloud.services import business_tables as forms
        with mutation(self.editor,self.project),CaptureQueriesContext(connection) as captured:
            full=forms.catalog(self.project,statistics=False)
            summary=forms.catalog(self.project,summary=True)
        self.assertIsNone(full['tables'][0]['rowCount']);self.assertIn('fields',full['tables'][0])
        self.assertNotIn('fields',summary['tables'][0]);self.assertIn('form.view',summary['tables'][0]['permissions'])
        self.assertFalse(any('COUNT(' in entry['sql'].upper() and 'pipecloud_businesstablerow' in entry['sql'] for entry in captured))

    def test_export_batches_keep_typed_sort_nulls_duplicates_and_filters(self):
        for index,value in enumerate([None,'2','1','2',None,'3']):
            BusinessTableRow.objects.create(table=self.table,values={'code':str(index),'quantity':value})
        for direction in ('asc','desc'):
            spec={'sort':[{'field':'quantity','direction':direction}],'fields':['code','quantity']}
            expected=data.query(self.adminctx,self.table.pk,{**spec,'page_size':500})['rows']
            with CaptureQueriesContext(connection) as captured:
                actual=[row for batch in data.record_batches(self.adminctx,self.table.pk,spec,size=2) for row in batch]
            self.assertEqual([row['values'] for row in actual],[row['values'] for row in expected])
            self.assertFalse(any('COUNT(' in entry['sql'].upper() or 'OFFSET' in entry['sql'].upper() for entry in captured))
        spec={'filter':{'field':'quantity','op':'gte','value':'2'},'fields':['code']}
        self.assertEqual(len([row for batch in data.record_batches(self.adminctx,self.table.pk,spec,size=1) for row in batch]),3)
