from io import BytesIO
from zipfile import ZipFile
from django.test import TransactionTestCase
from openpyxl import load_workbook

from pipecloud.models import BusinessTable, BusinessTableRow
from pipecloud.services import business_table_storage as storage
from platform_core.job_worker import run_one
from platform_core.models import Job
from . import test_arrivals as fixtures
from .services import Repository


class QueryExportTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_export_authorization_does_not_read_business_records(self):
        from unittest.mock import patch
        from platform_core.context import Context
        from . import exports
        with patch('plugins.pipecloud.exports.query', side_effect=AssertionError('授权不应读取业务记录')):
            exports.authorize(Context(self.user, self.project), {'fileIds':['role:ProjectConstraint']})

    def test_download_rechecks_permission_after_export_completion(self):
        from django.contrib.auth import get_user_model
        from pipecloud.models import AccessRole, UserProjectRole
        member = get_user_model().objects.create_user('export_member')
        role = AccessRole.objects.create(name='临时导出权限', permissions=['project.view','form.view','pipecloud.view'])
        UserProjectRole.objects.create(user=member,project=self.project,role=role)
        self.client.force_login(member)
        response = self.client.post(f'{self.prefix}files/batch-export/start/?project_id={self.project.pk}',
                                    {'fileIds':['role:ProjectConstraint']}, content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['jobId'])
        self.assertEqual(job.status,'succeeded',job.error)
        role.permissions.remove('form.view')
        role.save(update_fields=['permissions'])
        response = self.client.get(f'{self.prefix}files/batch-export/download/', {'project_id':self.project.pk,'jobId':job.pk})
        self.assertEqual(response.status_code,403,response.content)

    def test_library_offset_pagination_above_old_limit(self):
        repo = Repository(self.project, self.user, 'WeldLibraryRow')
        BusinessTableRow.objects.bulk_create([BusinessTableRow(table=repo.table,
            values={'record_key': f'r-{i}', 'library_seq': f'W-{i}'}) for i in range(10025)], batch_size=1000)
        response = self.client.get(f'{self.prefix}libraries/weld-library/', {'project_id': self.project.pk,
                                   'page_size': 5, 'offset': 10020, 'page': 1})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['total'], 10025)
        self.assertEqual(response.json()['rows'][0]['库序号'], 'W-10020')
        self.assertEqual(len(response.json()['rows']), 5)

    def test_export_task_uses_role_whitelist_and_generates_downloadable_excel_zip(self):
        repo = Repository(self.project, self.user, 'ProjectConstraint')
        repo.save({'rule_key': '=1+1', 'enabled': True, 'parameters': {}}, schema_revision=repo.table.revision)
        tree = self.client.get(f'{self.prefix}files/export-tree/', {'project_id': self.project.pk})
        self.assertEqual(tree.status_code, 200, tree.content)
        url = f'{self.prefix}files/batch-export/start/?project_id={self.project.pk}'
        bad = self.client.post(url, {'fileIds': ['../../settings.py']}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        response = self.client.post(url, {'fileIds': ['role:ProjectConstraint']}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['jobId'])
        self.assertEqual(job.status, 'succeeded', job.error)
        from platform_core.applications import create_application
        other = create_application(self.user, '其他导出应用', 'pipecloud')
        denied = self.client.get(f'{self.prefix}files/batch-export/download/', {'project_id': other.pk, 'jobId': job.pk})
        self.assertEqual(denied.status_code, 404)
        download = self.client.get(f'{self.prefix}files/batch-export/download/', {'project_id': self.project.pk, 'jobId': job.pk})
        self.assertEqual(download.status_code, 200)
        with ZipFile(BytesIO(b''.join(download.streaming_content))) as archive:
            self.assertEqual(len(archive.namelist()), 1)
            book = load_workbook(BytesIO(archive.read(archive.namelist()[0])))
            self.assertEqual(book.active.cell(2, 2).value, '=1+1')
            self.assertEqual(book.active.cell(2, 2).data_type, 's')

    def test_spool_query_without_model_explains_missing_geometry(self):
        response = self.client.get(f'{self.prefix}spools/', {'project_id': self.project.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()['modelAvailable'])
        self.assertEqual(response.json()['spools'], [])
