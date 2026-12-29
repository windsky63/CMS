from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase,override_settings
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .context import Context
from . import files,imports,jobs
from .models import RecordRevision,Event


class ImportTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.settings=override_settings(PRIVATE_MEDIA_ROOT=self.directory.name);self.settings.enable()
        self.user=get_user_model().objects.create_superuser('import_admin','','Test-password-849372')
        self.project=Project.objects.create(project_name='导入测试');self.ctx=Context(self.user,self.project)
        self.table=forms.save_definition(self.project,{'name':'导入表','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True},{'key':'quantity','label':'数量','type':'integer'}]})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        self.settings.disable();self.directory.cleanup();super().tearDown()

    def plan(self,text='编号,数量\nA,2\nB,3',mode='error'):
        item=files.upload(self.ctx,SimpleUploadedFile('input.csv',text.encode('utf-8')))
        return imports.inspect(self.ctx,{'table_id':self.table.pk,'file_id':item['id'],'mapping':{'编号':'code','数量':'quantity'},'key':'code','mode':mode})

    def execute(self,plan):
        job=jobs.enqueue(self.ctx,'platform.import_records',{'token':plan['token']})
        job=jobs.claim();jobs.execute(job.pk,job.lease_token);job.refresh_from_db();return job

    def test_preflight_rolls_back_rows_physical_audit_events(self):
        before=Event.objects.count();result=self.plan()
        self.assertEqual(result['created'],2);self.assertTrue(result['token'])
        self.assertFalse(self.table.rows.exists());self.assertFalse(storage.table_model(self.table).objects.exists());self.assertFalse(RecordRevision.objects.exists())
        self.assertEqual(Event.objects.count(),before+1) # only source file uploaded
        job=self.execute(result);self.assertEqual(job.status,'succeeded',job.error)
        self.assertEqual(self.table.rows.count(),2)

    def test_serial_only_import(self):
        from .models import FormSerialCounter
        self.table = forms.save_definition(self.project, {'name':'自动编号', 'fields':[
            {'key':'code','label':'流水号','serial':{'prefix':'CG','source':'quantity','start':9,'step':2,'digits':2}},
            {'key':'quantity','label':'数量','type':'integer'}]})
        item = files.upload(self.ctx,SimpleUploadedFile('input.csv',b'qty\n2\n3'))
        plan = imports.inspect(self.ctx, {'table_id': self.table.pk, 'file_id': item['id'], 'mapping': {'qty':'quantity'}})
        self.assertEqual(plan['created'],2)
        self.assertFalse(FormSerialCounter.objects.exists())
        job = self.execute(plan)
        self.assertEqual(job.status,'succeeded',job.error)
        self.assertEqual([r.values['code'] for r in self.table.rows.order_by('pk')], ['CG-2-09','CG-3-11'])

    def test_validation_reports_line_and_no_token(self):
        result=self.plan('编号,数量\nA,2\nB,2.5')
        self.assertIsNone(result['token']);self.assertEqual(result['errors'][0]['row'],3)
        self.assertIsNotNone(result['error_file'])
        version,stream=files.download(self.ctx,result['error_file']['id'],result['error_file']['version'])
        with stream:self.assertIn('3,',stream.read().decode('utf-8-sig'))
        self.assertFalse(self.table.rows.exists())

    def test_duplicate_modes_and_stale_execution_are_atomic(self):
        forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':'A','quantity':'1'}})
        self.assertIsNone(self.plan()['token'])
        skipped=self.plan(mode='skip');self.assertEqual(skipped['skipped'],1)
        plan=self.plan(mode='update');self.assertEqual(plan['updated'],1)
        row=self.table.rows.get();forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'revision':row.revision,'values':{'code':'A','quantity':'9'}},row.pk)
        job=self.execute(plan);self.assertEqual(job.status,'failed')
        self.assertEqual(self.table.rows.count(),1);row.refresh_from_db();self.assertEqual(row.values['quantity'],'9')

    def test_token_scope_and_tampering(self):
        plan=self.plan()
        with self.assertRaises(ValidationError):imports.authorize(self.ctx,{'token':plan['token']+'bad'})
        other=Project.objects.create(project_name='其他')
        with self.assertRaises(ValidationError):imports.authorize(Context(self.user,other),{'token':plan['token']})

    def test_real_subprocess_import_and_idempotent_submission(self):
        from .job_worker import run_one
        plan=self.plan()
        first=jobs.enqueue(self.ctx,'platform.import_records',{'token':plan['token']},key='confirmed')
        again=jobs.enqueue(self.ctx,'platform.import_records',{'token':plan['token']},key='confirmed')
        self.assertEqual(first.pk,again.pk)
        self.assertTrue(run_one());first.refresh_from_db()
        self.assertEqual(first.status,'succeeded',first.error)
        self.assertEqual(self.table.rows.count(),2)

    def test_xlsx_headers_and_formula_rejection(self):
        from openpyxl import Workbook
        from io import BytesIO
        book=Workbook();sheet=book.active;sheet.append(['编号','数量']);sheet.append(['X',4]);stream=BytesIO();book.save(stream)
        item=files.upload(self.ctx,SimpleUploadedFile('input.xlsx',stream.getvalue()))
        result=imports.inspect(self.ctx,{'table_id':self.table.pk,'file_id':item['id']})
        self.assertEqual(result['headers'],['编号','数量']);self.assertEqual(result['total'],1)
        sheet.append(['Y','=1+2']);stream=BytesIO();book.save(stream)
        item=files.upload(self.ctx,SimpleUploadedFile('formula.xlsx',stream.getvalue()))
        with self.assertRaises(ValidationError):imports.read(self.ctx,item['id'],1)

    def test_preview_preserves_zero_and_false_cells(self):
        from openpyxl import Workbook
        from io import BytesIO
        book=Workbook();sheet=book.active;sheet.append(['编号','数量','状态']);sheet.append(['ZERO',0,False]);stream=BytesIO();book.save(stream)
        item=files.upload(self.ctx,SimpleUploadedFile('zero.xlsx',stream.getvalue()))
        result=imports.inspect(self.ctx,{'table_id':self.table.pk,'file_id':item['id']})
        self.assertEqual(result['sample'],[['ZERO','0','False']])

    def test_xlsx_export_preserves_literal_formula_and_large_integer(self):
        from openpyxl import load_workbook
        from .job_worker import run_one
        forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':'=SUM(1,2)','quantity':'9223372036854775807'}})
        job=jobs.enqueue(self.ctx,'platform.export_xlsx',{'table_id':self.table.pk})
        self.assertTrue(run_one());job.refresh_from_db();self.assertEqual(job.status,'succeeded',job.error)
        version,stream=files.download(self.ctx,job.result['file_id'])
        with stream:
            workbook=load_workbook(stream,read_only=True,data_only=False)
            try:
                row=list(workbook.active.rows)[1]
                self.assertEqual(row[0].value,'=SUM(1,2)');self.assertEqual(row[0].data_type,'s')
                self.assertEqual(row[1].value,'9223372036854775807')
            finally:workbook.close()

    def bulk_plan(self,text):
        from .models import BulkImport
        item=files.upload(self.ctx,SimpleUploadedFile('bulk.csv',text.encode('utf-8')))
        result=imports.inspect(self.ctx,{'table_id':self.table.pk,'file_id':item['id'],'bulk':True,'mapping':{'编号':'code','数量':'quantity'},'key':'code','mode':'error'})
        run=BulkImport.objects.get(pk=result['bulk_run_id']);job=jobs.claim();jobs.execute(job.pk,job.lease_token);job.refresh_from_db();run.refresh_from_db()
        self.assertEqual(job.status,'succeeded',job.error)
        return run,job

    def test_bulk_preflight_and_resumable_commits(self):
        from unittest.mock import patch
        from . import bulk_imports
        text='编号,数量\n'+'\n'.join(f'B{index},{index}' for index in range(201))
        run,preflight=self.bulk_plan(text)
        self.assertEqual(run.status,'ready');self.assertFalse(self.table.rows.exists())
        bulk_imports.start(self.ctx,run.pk);job=jobs.claim();original=imports.apply
        def fail_second(*args,**kwargs):
            if kwargs.get('records',[(0,{})])[0][0]>101:raise ValidationError('模拟第二批失败')
            return original(*args,**kwargs)
        with patch('platform_core.bulk_imports.imports.apply',side_effect=fail_second):jobs.execute(job.pk,job.lease_token)
        job.refresh_from_db();run.refresh_from_db()
        self.assertEqual(job.status,'failed');self.assertEqual(run.completed,100);self.assertEqual(self.table.rows.count(),100)
        jobs.retry(self.ctx,job.pk);again=jobs.claim();jobs.execute(again.pk,again.lease_token);again.refresh_from_db();run.refresh_from_db()
        self.assertEqual(again.status,'succeeded',again.error);self.assertEqual(run.completed,201)
        self.assertEqual(self.table.rows.count(),201);self.assertEqual(run.counts['created'],201)

    def test_bulk_duplicate_keys_across_chunks_rejected_and_reported(self):
        text='编号,数量\n'+'\n'.join(f'B{index},1' for index in range(101))+'\nB0,2'
        run,job=self.bulk_plan(text)
        self.assertEqual(run.status,'invalid');self.assertFalse(self.table.rows.exists())
        self.assertIn('file_id',job.result)
        from .bulk_imports import start
        with self.assertRaises(ValidationError):start(self.ctx,run.pk)

    def test_bulk_cannot_execute_without_confirmation_or_repeat_preflight(self):
        run,job=self.bulk_plan('编号,数量\nB1,1')
        unauthorized=jobs.enqueue(self.ctx,'platform.bulk_import',{'run_id':run.pk})
        claimed=jobs.claim();jobs.execute(claimed.pk,claimed.lease_token);unauthorized.refresh_from_db()
        self.assertEqual(unauthorized.status,'failed');self.assertFalse(self.table.rows.exists())
        repeat=jobs.enqueue(self.ctx,'platform.preflight_import',{'run_id':run.pk})
        claimed=jobs.claim();jobs.execute(claimed.pk,claimed.lease_token);repeat.refresh_from_db()
        self.assertEqual(repeat.status,'failed');run.refresh_from_db();self.assertEqual(run.status,'ready')

    def test_bulk_cancel_after_committed_chunk_can_resume(self):
        from .bulk_imports import start
        from unittest.mock import patch
        text='编号,数量\n'+'\n'.join(f'C{index},1' for index in range(101))
        run,_=self.bulk_plan(text);start(self.ctx,run.pk);job=jobs.claim()
        original=jobs.JobContext.checkpoint;cancelled=[False]
        def checkpoint(context,progress,message=''):
            if progress>0 and not cancelled[0]:cancelled[0]=True;jobs.cancel(self.ctx,job.pk)
            return original(context,progress,message)
        with patch.object(jobs.JobContext,'checkpoint',checkpoint):jobs.execute(job.pk,job.lease_token)
        job.refresh_from_db();run.refresh_from_db()
        self.assertEqual(job.status,'cancelled');self.assertEqual(run.completed,100);self.assertEqual(self.table.rows.count(),100)
        jobs.retry(self.ctx,job.pk);claimed=jobs.claim();jobs.execute(claimed.pk,claimed.lease_token)
        self.assertEqual(self.table.rows.count(),101)

    def test_bulk_account_deactivation_stops_next_chunk_without_losing_committed_rows(self):
        from .bulk_imports import start
        from unittest.mock import patch
        text='编号,数量\n'+'\n'.join(f'P{index},1' for index in range(101))
        run,_=self.bulk_plan(text);start(self.ctx,run.pk);job=jobs.claim();original=jobs.JobContext.checkpoint
        def checkpoint(context,progress,message=''):
            if progress>0:get_user_model().objects.filter(pk=self.user.pk).update(is_active=False)
            return original(context,progress,message)
        with patch.object(jobs.JobContext,'checkpoint',checkpoint):jobs.execute(job.pk,job.lease_token)
        job.refresh_from_db();run.refresh_from_db()
        self.assertEqual(job.status,'failed');self.assertEqual(run.completed,100);self.assertEqual(self.table.rows.count(),100)
        get_user_model().objects.filter(pk=self.user.pk).update(is_active=True)
        jobs.retry(self.ctx,job.pk);claimed=jobs.claim();jobs.execute(claimed.pk,claimed.lease_token)
        self.assertEqual(self.table.rows.count(),101)

    def test_bulk_full_capacity_with_real_worker(self):
        import os
        if os.environ.get('ERP_IMPORT_CAPACITY')!='1':self.skipTest('设置 ERP_IMPORT_CAPACITY=1 运行实际 10000 行容量验收')
        from .models import BulkImport,Job
        from .job_worker import run_one
        from .bulk_imports import start
        text='编号,数量\n'+'\n'.join(f'CAP-{index},{index}' for index in range(10000))
        item=files.upload(self.ctx,SimpleUploadedFile('capacity.csv',text.encode('utf-8')))
        result=imports.inspect(self.ctx,{'table_id':self.table.pk,'file_id':item['id'],'bulk':True,'mapping':{'编号':'code','数量':'quantity'},'key':'code','mode':'error'})
        self.assertTrue(run_one())
        run=BulkImport.objects.get(pk=result['bulk_run_id']);job=Job.objects.get(pk=result['job_id'])
        self.assertEqual(job.status,'succeeded',job.error);self.assertEqual(run.status,'ready');self.assertEqual(run.total,10000)
        self.assertFalse(self.table.rows.exists())
        execute_job=start(self.ctx,run.pk);self.assertTrue(run_one());run.refresh_from_db();execute_job.refresh_from_db()
        self.assertEqual(execute_job.status,'succeeded',f'{execute_job.error}; committed={run.completed}')
        self.assertEqual(run.status,'completed');self.assertEqual(run.completed,10000);self.assertEqual(run.counts['created'],10000)
        self.assertEqual(self.table.rows.count(),10000);self.assertEqual(storage.table_model(self.table).objects.count(),10000)
