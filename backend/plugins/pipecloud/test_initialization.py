from io import BytesIO
from tempfile import TemporaryDirectory
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.contrib.auth import get_user_model
from openpyxl import Workbook
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.context import Context
from platform_core.applications import create_application
from .models import Workspace
from .services import Repository
from . import initialization


class GeneratedSequenceTests(SimpleTestCase):
    def workbook(self, sheets):
        book = Workbook()
        book.remove(book.active)
        for name, records in sheets.items():
            sheet = book.create_sheet(name)
            for record in records:
                sheet.append(record)
        content = BytesIO()
        book.save(content)
        content.seek(0)
        return content

    def test_missing_column_and_blanks_generate_stable_ids_across_sheets(self):
        content = self.workbook({
            'first': [['单元号', '管线号'], ['U1', 'P1'], [None, None], ['U1', 'P2']],
            'second': [['库序号', '单元号'], ['INIT-000001', 'U2'], [None, 'U3']],
        })
        rows = initialization.read_workbook(content)
        sequences = [row['library_seq'] for values in rows.values() for row in values]
        self.assertEqual(sequences, ['INIT-000002', 'INIT-000003', 'INIT-000001', 'INIT-000004'])
        content.seek(0)
        self.assertEqual(initialization.read_workbook(content), rows)

    def test_supplied_duplicates_and_unrecognized_workbooks_are_rejected(self):
        for sheets in ({'first': [['库序号'], ['A']], 'second': [['库序号'], ['A']]},
                       {'notes': [['随意说明'], ['没有业务数据']]}):
            with self.assertRaises(ValidationError):
                initialization.read_workbook(self.workbook(sheets))

    def test_recognized_business_fields_are_partitioned_and_previewed_by_table(self):
        content = self.workbook({'焊口': [
            ['单元号', '材质代码', '壁厚号', 'RT检测报告号', 'PT检测状态', '焊接方法', '组对日期', '现场备注'],
            ['U1', 'CS', 'SCH40', 'RT-001', '合格', 'GTAW', '2026-12-24', '保留'],
            ['U2', 'SS', None, None, None, None, None, None],
        ]})
        rows = initialization.read_workbook(content)['焊口']
        tables = {table['role']: table for table in initialization.table_previews(rows)}
        self.assertEqual(tables['InitializationWeldRow']['total'], 2)
        self.assertEqual(tables['WeldCommonData']['total'], 2)
        self.assertEqual(tables['WeldCommonData']['rows'][0]['材质代号'], 'CS')
        self.assertEqual(tables['WeldRtInspection']['total'], 1)
        self.assertEqual(tables['WeldRtInspection']['rows'][0]['RT检测报告号'], 'RT-001')
        self.assertEqual(tables['WeldPtInspection']['rows'][0]['PT检测状态'], '合格')
        self.assertEqual(tables['WeldWeldingData']['rows'][0]['焊接方法'], 'GTAW')
        self.assertEqual(tables['WeldFitupData']['rows'][0]['组对日期'], '2026-12-24')
        self.assertEqual(rows[0]['_extra'], {'现场备注': '保留'})
        self.assertNotIn('WeldMtInspection', tables)

    def test_preview_limits_each_table_independently_and_keeps_total(self):
        content = self.workbook({'焊口': [['单元号', 'RT检测报告号']] + [
            ['U1', f'RT-{index}' if index >= 110 else None] for index in range(230)
        ]})
        tables = {table['role']: table for table in initialization.table_previews(initialization.read_workbook(content)['焊口'])}
        self.assertEqual(tables['WeldRtInspection']['total'], 120)
        self.assertEqual(len(tables['WeldRtInspection']['rows']), 100)
        self.assertEqual(tables['WeldRtInspection']['rows'][0]['库序号'], 'INIT-000111')

    def test_aliases_for_the_same_business_field_are_rejected(self):
        with self.assertRaisesMessage(ValidationError, '重复业务字段'):
            initialization.read_workbook(self.workbook({'焊口': [['焊接方法', '焊接方式'], ['GTAW', 'SMAW']]}))

    def test_retired_record_metadata_fields_are_not_imported_as_extra_data(self):
        from .services import templates
        self.assertNotIn('WeldRecordMetadata',templates())
        content=self.workbook({'焊口':[['单元号','创建人(必填)','数据状态','手动修改字符数','记录标识','焊口','created_by','现场备注'],['U1','Old owner','old','25','old-id','old-weld','old-user','保留']]})
        rows=initialization.read_workbook(content)['焊口']
        self.assertEqual(rows[0]['_extra'],{'现场备注':'保留'})
        self.assertNotIn('WeldRecordMetadata',rows[0]['_tables'])
        self.assertNotIn('WeldRecordMetadata',{table['role'] for table in initialization.table_previews(rows)})


class InitializationImportTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        override.enable()
        self.addCleanup(override.disable)
        self.user = get_user_model().objects.create_superuser('import_admin', '', 'Test-password-749823')
        self.project = create_application(self.user, '初始化项目', 'pipecloud')
        self.ctx = Context(self.user, self.project)

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def file(self, duplicate=False):
        book = Workbook()
        sheet = book.active
        sheet.append(['库序号', '单元号', '管线号', '焊口区域', '材质代码', '接头类型', '壁厚', '寸径', '现场备注'])
        sheet.append(['W-001', 'U1', 'P1', 'S', 'CS', 'BW', '10', '12', '保留备注'])
        if duplicate:
            sheet.append(['W-001', 'U1', 'P1', 'S', 'CS', 'BW', '10', '12', '重复'])
        content = BytesIO()
        book.save(content)
        return SimpleUploadedFile('welds.xlsx', content.getvalue())

    def test_upload_returns_busy_without_waiting_or_retaining_another_file(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import transaction,close_old_connections
        from pipecloud.models import Project
        from .models import InitializationArtifact
        from platform_core.models import StoredFile
        def upload():
            close_old_connections()
            try:
                from django.test import Client
                client=Client();client.force_login(self.user)
                return client.post(f'/api/pipecloud/pipecloud/business/uploads/initialization-upload/?project_id={self.project.pk}',{'files':self.file()})
            finally:close_old_connections()
        pool=ThreadPoolExecutor(max_workers=1)
        try:
            with transaction.atomic():
                Project.objects.select_for_update().get(pk=self.project.pk)
                response=pool.submit(upload).result(timeout=5)
                self.assertEqual(response.status_code,409,response.content)
                self.assertIn('正在写入',response.json()['error'])
        finally:pool.shutdown(wait=True)
        self.assertFalse(InitializationArtifact.objects.exists())
        self.assertFalse(StoredFile.objects.exists())

    def test_confirmation_reuses_locked_schemas_and_preserves_record_audits(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from platform_core.models import RecordRevision
        content=GeneratedSequenceTests().workbook({'焊口':[['单元号','管线号']]+[['U1',f'P-{i}'] for i in range(30)]})
        item=initialization.upload(self.ctx,[SimpleUploadedFile('batch.xlsx',content.getvalue())])['results'][0]
        with CaptureQueriesContext(connection) as queries:
            result=initialization.confirm(self.ctx,{'artifactId':item['artifactId']})
        reads=[query['sql'] for query in queries if query['sql'].startswith('SELECT') and 'FROM `pipecloud_businesstable`' in query['sql']]
        self.assertEqual(result['rowCount'],30)
        self.assertLess(len(reads),60)
        self.assertEqual(RecordRevision.objects.filter(project_id_value=self.project.pk).count(),61)

    def test_later_chunk_failure_rolls_back_prior_chunks_and_can_be_retried(self):
        from unittest.mock import patch
        from platform_core.models import RecordRevision, Event
        from pipecloud.models import BusinessTableKey
        content = GeneratedSequenceTests().workbook({'焊口': [['单元号', '管线号']] + [
            ['U1', f'P-{index}'] for index in range(201)
        ]})
        item = initialization.upload(self.ctx, [SimpleUploadedFile('chunks.xlsx', content.getvalue())])['results'][0]
        events_before = Event.objects.count()
        original = Repository.create_many
        calls = 0
        def create(repo, records, **kwargs):
            nonlocal calls
            if repo.role == 'InitializationWeldRow':
                calls += 1
                if calls == 2:
                    raise ValidationError('模拟后续批次失败')
            return original(repo, records, **kwargs)
        with patch.object(Repository, 'create_many', create), self.assertRaises(ValidationError):
            initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        self.assertFalse(RecordRevision.objects.filter(project_id_value=self.project.pk).exists())
        self.assertFalse(BusinessTableKey.objects.filter(table__project=self.project).exists())
        self.assertEqual(Event.objects.count(), events_before)
        for table in BusinessTable.objects.filter(project=self.project):
            self.assertFalse(table.rows.exists())
            self.assertFalse(storage.table_model(table).objects.exists())
        self.assertIsNone(Workspace.objects.get(project=self.project).initialization_imported_at)
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId': item['artifactId']})['rowCount'], 201)

    def test_preview_confirm_and_reimport_are_isolated_and_preserve_extra_columns(self):
        uploaded = initialization.upload(self.ctx, [self.file()])
        item = uploaded['results'][0]
        self.assertEqual(item['totalRows'], 1)
        self.assertIn('现场备注', item['preview']['extraColumns'])
        self.assertFalse(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.exists())
        result = initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        self.assertEqual(result['rowCount'], 1)
        extra = Repository(self.project, self.user, 'InitializationWeldExtraData').rows()[0]['values']
        self.assertEqual(extra['custom_fields'], {'现场备注': '保留备注'})
        with self.assertRaisesMessage(ValidationError, '不能再次导入'):
            initialization.upload(self.ctx, [self.file()])
        with self.assertRaises(ValidationError):
            initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        other = create_application(self.user, '另一个项目', 'pipecloud')
        from .models import InitializationArtifact
        with self.assertRaises(InitializationArtifact.DoesNotExist):
            initialization.confirm(Context(self.user, other), {'artifactId': item['artifactId']})
        self.assertFalse(Repository(other, self.user, 'InitializationWeldRow').table.rows.exists())

    def test_upload_does_not_parse_the_entire_workbook_twice_for_preview(self):
        from unittest.mock import patch
        with patch.object(initialization,'read_workbook',wraps=initialization.read_workbook) as read:
            result=initialization.upload(self.ctx,[self.file()])
        self.assertEqual(read.call_count,1)
        self.assertEqual(result['results'][0]['preview']['total'],1)

    def test_invalid_file_does_not_consume_the_single_import(self):
        with self.assertRaises(ValidationError):
            initialization.upload(self.ctx, [self.file(duplicate=True)])
        self.assertIsNone(Workspace.objects.get(project=self.project).initialization_imported_at)
        uploaded = initialization.upload(self.ctx, [self.file()])
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId': uploaded['results'][0]['artifactId']})['rowCount'], 1)

    def test_preview_matches_saved_business_tables_and_weld_relations(self):
        content = GeneratedSequenceTests().workbook({'焊口': [
            ['单元号', 'RT检测报告号', 'RT检测日期', 'PT检测状态', '焊接方法', '壁厚', '现场备注'],
            ['U1', 'RT-001', '2026-12-24', '合格', 'GTAW', '10', '保留'],
            ['U2', None, None, None, None, '12', None],
        ]})
        item = initialization.upload(self.ctx, [SimpleUploadedFile('inspection.xlsx', content.getvalue())])['results'][0]
        self.assertFalse(Repository(self.project, self.user, 'WeldRtInspection').table.rows.exists())
        tables = {table['role']: table for table in item['preview']['tables']}
        self.assertNotIn('RT检测报告号', item['preview']['extraColumns'])
        initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        welds = Repository(self.project, self.user, 'InitializationWeldRow').rows()
        common = Repository(self.project, self.user, 'WeldCommonData').rows()
        self.assertEqual(welds[0]['values']['common_data'], common[0]['values']['record_key'])
        for role in tables:
            records = Repository(self.project, self.user, role).rows()
            self.assertEqual(len(records), tables[role]['total'])
        rt = Repository(self.project, self.user, 'WeldRtInspection').rows()[0]['values']
        self.assertEqual(rt['weld'], welds[0]['values']['record_key'])
        self.assertEqual(rt['report_no'], 'RT-001')
        self.assertEqual(rt['inspection_date'], '2026-12-24')
        extras = Repository(self.project, self.user, 'InitializationWeldExtraData').rows()[0]['values']
        self.assertEqual(extras['custom_fields'], {'现场备注': '保留'})

    def test_detail_write_failure_rolls_back_all_tables(self):
        from unittest.mock import patch
        content = GeneratedSequenceTests().workbook({'焊口': [['单元号', 'RT检测报告号'], ['U1', 'RT-001']]})
        item = initialization.upload(self.ctx, [SimpleUploadedFile('inspection.xlsx', content.getvalue())])['results'][0]
        original = Repository.create_many
        def save(repo, *args, **kwargs):
            if repo.role == 'WeldRtInspection':
                raise ValidationError('模拟检测表写入失败')
            return original(repo, *args, **kwargs)
        with patch.object(Repository, 'create_many', save), self.assertRaises(ValidationError):
            initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        for role in ('WeldCommonData', 'InitializationWeldRow', 'DataSourceFile', 'WeldRtInspection'):
            self.assertFalse(Repository(self.project, self.user, role).table.rows.exists())
        self.assertIsNone(Workspace.objects.get(project=self.project).initialization_imported_at)
        initialization.confirm(self.ctx, {'artifactId': item['artifactId']})

    def test_xlsm_extension_is_accepted_by_the_public_file_center(self):
        content = self.file().read()
        uploaded = initialization.upload(self.ctx, [SimpleUploadedFile('initialization.xlsm', content)])
        self.assertEqual(uploaded['results'][0]['filename'], 'initialization.xlsm')
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId': uploaded['results'][0]['artifactId']})['rowCount'], 1)

    def test_api_rejects_second_confirmation_without_modifying_rows(self):
        self.client.force_login(self.user)
        prefix = '/api/pipecloud/pipecloud/business/'
        response = self.client.post(f'{prefix}uploads/initialization-upload/?project_id={self.project.pk}', {'files': self.file()})
        self.assertEqual(response.status_code, 200, response.content)
        body = {'artifactId': response.json()['results'][0]['artifactId']}
        path = f'{prefix}file-parser/confirm/?project_id={self.project.pk}'
        for mode in ('append', 'replace'):
            refused = self.client.post(path, {**body, 'importMode': mode}, content_type='application/json')
            self.assertEqual(refused.status_code, 400)
        self.assertEqual(self.client.post(path, body, content_type='application/json').status_code, 200)
        second = self.client.post(path, body, content_type='application/json')
        self.assertEqual(second.status_code, 400)
        self.assertEqual(len(Repository(self.project, self.user, 'InitializationWeldRow').rows()), 1)

    def test_initialization_runs_in_public_worker_and_keeps_operational_state_on_repeat(self):
        from platform_core import jobs
        from platform_core.job_worker import run_one
        uploaded = initialization.upload(self.ctx, [self.file()])
        initialization.confirm(self.ctx, {'artifactId': uploaded['results'][0]['artifactId']})
        job = jobs.enqueue(self.ctx, 'pipecloud.initialize', {})
        self.assertTrue(run_one())
        job.refresh_from_db()
        self.assertEqual(job.status, 'succeeded', job.error)
        self.assertEqual(job.result['weld_count'], 1)
        output = Repository(self.project, self.user, 'WeldLibraryRow')
        row = output.rows()[0]
        output.save({'completed_flag': True, 'material_cutting_status': True, 'priority': 12},
                    row_id=row['id'], revision=row['revision'], schema_revision=output.table.revision)
        job = jobs.enqueue(self.ctx, 'pipecloud.initialize', {})
        self.assertTrue(run_one())
        job.refresh_from_db()
        self.assertEqual(job.status, 'succeeded', job.error)
        self.assertEqual(len(output.rows()), 1)
        values = output.rows()[0]['values']
        self.assertTrue(values['completed_flag'])
        self.assertTrue(values['material_cutting_status'])
        self.assertEqual(values['priority'], '12')

    def test_failed_confirmation_rolls_back_rows_and_can_be_retried(self):
        from unittest.mock import patch
        item = initialization.upload(self.ctx, [self.file()])['results'][0]
        original = Repository.create_many
        def save(repo, *args, **kwargs):
            if repo.role == 'InitializationWeldExtraData':
                raise ValidationError('模拟扩展字段校验失败')
            return original(repo, *args, **kwargs)
        with patch.object(Repository, 'create_many', save), self.assertRaises(ValidationError):
            initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
        self.assertFalse(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.exists())
        self.assertFalse(Repository(self.project, self.user, 'DataSourceFile').table.rows.exists())
        self.assertIsNone(Workspace.objects.get(project=self.project).initialization_imported_at)
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId': item['artifactId']})['rowCount'], 1)

    def test_two_concurrent_confirmations_only_import_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import close_old_connections
        item = initialization.upload(self.ctx, [self.file()])['results'][0]
        def confirm():
            close_old_connections()
            try:
                initialization.confirm(self.ctx, {'artifactId': item['artifactId']})
                return 'success'
            except ValidationError:
                return 'rejected'
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: confirm(), range(2)))
        self.assertCountEqual(results, ['success', 'rejected'])
        self.assertEqual(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.count(), 1)
