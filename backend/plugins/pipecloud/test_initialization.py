from io import BytesIO
from tempfile import TemporaryDirectory
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings
from django.contrib.auth import get_user_model
from openpyxl import Workbook
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.context import Context
from platform_core.applications import create_application
from .models import Workspace
from .services import Repository
from . import initialization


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

    def test_invalid_file_does_not_consume_the_single_import(self):
        with self.assertRaises(ValidationError):
            initialization.upload(self.ctx, [self.file(duplicate=True)])
        self.assertIsNone(Workspace.objects.get(project=self.project).initialization_imported_at)
        uploaded = initialization.upload(self.ctx, [self.file()])
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId': uploaded['results'][0]['artifactId']})['rowCount'], 1)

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
        original = Repository.save
        def save(repo, *args, **kwargs):
            if repo.role == 'InitializationWeldExtraData':
                raise ValidationError('模拟扩展字段校验失败')
            return original(repo, *args, **kwargs)
        with patch.object(Repository, 'save', save), self.assertRaises(ValidationError):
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
