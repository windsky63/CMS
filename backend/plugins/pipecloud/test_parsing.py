from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.job_worker import run_one
from platform_core.models import Job
from . import test_arrivals as fixtures
from .services import Repository

IDF = b'-6 LINE-100\n100 0 0 100 100000 0 100 100 1 0 0 0 0 0\n-20 PIPE-A\n-21 PIPE CS\n'


class ParsingIntegrationTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_idf_task_preview_and_model_confirmation_are_separate_and_idempotent(self):
        response = self.client.post(f'{self.prefix}uploads/design/?project_id={self.project.pk}',
                                    {'files': SimpleUploadedFile('LINE-100.idf', IDF)})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        self.assertTrue(job.result['parseToken'])
        from platform_core.applications import create_application
        other = create_application(self.user, '其他模型应用', 'pipecloud')
        foreign = self.client.get(f'{self.prefix}file-parser/design-preview/',
                                  {'project_id': other.pk, 'parseToken': job.result['parseToken']})
        self.assertEqual(foreign.status_code, 404)
        foreign = self.client.post(f'{self.prefix}file-parser/design-confirm/?project_id={other.pk}',
                                   {'parseToken': job.result['parseToken']}, content_type='application/json')
        self.assertEqual(foreign.status_code, 404)
        self.assertEqual(Repository(self.project, self.user, 'IdfModelVersion').rows(), [])
        params = {'project_id': self.project.pk, 'parseToken': job.result['parseToken']}
        response = self.client.get(f'{self.prefix}file-parser/design-preview/', params)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['model']['components'][0]['type'], 'pipe')
        url = f'{self.prefix}file-parser/design-confirm/?project_id={self.project.pk}'
        result = self.client.post(url, {'parseToken': job.result['parseToken']}, content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        count = Repository(self.project, self.user, 'IdfComponent').table.rows.count()
        self.assertGreater(count, 0)
        self.assertEqual(self.client.post(url, {'parseToken': job.result['parseToken']}, content_type='application/json').status_code, 200)
        self.assertEqual(Repository(self.project, self.user, 'IdfComponent').table.rows.count(), count)
        self.assertFalse(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.exists())

    def test_design_upload_rejects_paths_and_mixed_formats(self):
        url = f'{self.prefix}uploads/design/?project_id={self.project.pk}'
        response = self.client.post(url, {'files': SimpleUploadedFile('bad.exe', b'unknown')})
        self.assertEqual(response.status_code, 400)
        response = self.client.post(url, {'files': [SimpleUploadedFile('a.idf', IDF), SimpleUploadedFile('b.pcf', b'PIPELINE-REFERENCE LINE-100')]})
        self.assertEqual(response.status_code, 400)

    def test_pcf_material_results_do_not_create_an_idf_model(self):
        content = b'''PIPELINE-REFERENCE LINE-100
UNITS-BORE MM
UNITS-CO-ORDS MM
PIPE
    END-POINT 0 0 0 100
    END-POINT 1000 0 0 100
    ITEM-CODE PIPE-A
    SKEY PIPE
MATERIALS
    ITEM-CODE PIPE-A
        DESCRIPTION PIPE CS
'''
        response = self.client.post(f'{self.prefix}uploads/design/?project_id={self.project.pk}',
                                    {'files': SimpleUploadedFile('LINE-100.pcf', content)})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        preview = self.client.get(f'{self.prefix}file-parser/design-preview/', {'project_id': self.project.pk, 'parseToken': job.result['parseToken']})
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertIsNone(preview.json()['model'])
        self.assertTrue(preview.json()['preview']['rows'])
        confirm = self.client.post(f'{self.prefix}file-parser/design-confirm/?project_id={self.project.pk}',
                                   {'parseToken': job.result['parseToken']}, content_type='application/json')
        self.assertEqual(confirm.status_code, 200, confirm.content)
        self.assertFalse(confirm.json()['modelSaved'])
        self.assertEqual(Repository(self.project, self.user, 'IdfModelVersion').rows(), [])
