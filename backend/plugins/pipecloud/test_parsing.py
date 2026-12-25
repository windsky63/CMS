import json
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TransactionTestCase
from django.urls import resolve, Resolver404

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.job_worker import run_one
from platform_core.models import Job
from . import test_arrivals as fixtures
from .services import Repository

IDF = b'-6 LINE-100\n100 0 0 100 100000 0 100 100 1 0 0 0 0 0\n-20 PIPE-A\n-21 PIPE CS\n'
PCF = b'PIPELINE-REFERENCE LINE-100\nUNITS-BORE MM\nUNITS-CO-ORDS MM\nPIPE\n    END-POINT 0 0 0 100\n    END-POINT 1000 0 0 100\n    ITEM-CODE PIPE-A\n    ITEM-DESCRIPTION PIPE CS\n    SKEY PIPE\n'


class RemovedCompatibilityTests(SimpleTestCase):
    def test_old_routes_and_task_type_are_removed(self):
        from platform_core.jobs import definitions
        for path in ('pipecloud/legacy/summary/', 'pipecloud/legacy/uploads/design/',
                     'pipecloud/legacy/file-parser/design-preview/', 'pipecloud/legacy/file-parser/design-confirm/',
                     'pipecloud/business/uploads/design/', 'pipecloud/business/file-parser/design-preview/'):
            with self.subTest(path=path), self.assertRaises(Resolver404):
                resolve('/api/pipecloud/' + path)
        self.assertNotIn('pipecloud.parse', definitions())
        import plugins.pcf_idf.api as api
        self.assertFalse(hasattr(api, 'legacy_pcf'))


class ParsingIntegrationTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def parse(self, name='LINE-100.idf', content=IDF, units=None):
        payload = {'files': SimpleUploadedFile(name, content)}
        if units is not None:
            payload['units'] = json.dumps(units)
        response = self.client.post(f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}',
                                    payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        return job

    def publish(self, job, project=None):
        return self.client.post(f'/api/pipecloud/pipecloud/models/publish/?project_id={(project or self.project).pk}',
                                {'job_id': job.pk}, content_type='application/json')

    def test_shared_parse_preview_and_model_publication_are_separate_and_idempotent(self):
        job = self.parse()
        from platform_core.applications import create_application
        other = create_application(self.user, '其他模型应用', 'pipecloud')
        self.assertEqual(self.publish(job, other).status_code, 404)
        self.assertEqual(Repository(self.project, self.user, 'IdfModelVersion').rows(), [])
        response = self.client.get(f'/api/pipecloud/pcf_idf/jobs/{job.pk}/result/', {'project_id': self.project.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['model']['components'][0]['type'], 'pipe')
        result = self.publish(job)
        self.assertEqual(result.status_code, 200, result.content)
        count = Repository(self.project, self.user, 'IdfComponent').table.rows.count()
        self.assertGreater(count, 0)
        self.assertEqual(self.publish(job).json(), result.json())
        self.assertEqual(Repository(self.project, self.user, 'IdfComponent').table.rows.count(), count)
        self.assertFalse(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.exists())

    def test_pcf_uses_the_same_model_publication_flow(self):
        job = self.parse('LINE-100.pcf', PCF)
        preview = self.client.get(f'/api/pipecloud/pcf_idf/jobs/{job.pk}/result/', {'project_id': self.project.pk})
        self.assertEqual(set(preview.json()['sheets']), {'材料表', '焊口表'})
        self.assertTrue(preview.json()['model']['components'])
        result = self.publish(job)
        self.assertEqual(result.status_code, 200, result.content)
        self.assertTrue(result.json()['modelSaved'])

    def test_replaced_source_is_rejected_before_publication(self):
        from platform_core import files
        from platform_core.context import Context
        job = self.parse()
        source = job.payload['files'][0]
        files.upload(Context(self.user, self.project), SimpleUploadedFile('LINE-100.idf', IDF),
                     source['id'], source['revision'])
        response = self.publish(job)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(Repository(self.project, self.user, 'IdfModelVersion').rows(), [])

    def test_long_source_names_publish_without_exceeding_historical_index_fields(self):
        job = self.parse('a' * 116 + '.idf', units=['u' * 120])
        response = self.publish(job)
        self.assertEqual(response.status_code, 200, response.content)
        component = Repository(self.project, self.user, 'IdfComponent').rows()[0]['values']
        self.assertLessEqual(len(component['component_id']), 255)
        self.assertLessEqual(len(component['pipeline_id']), 255)
        self.assertEqual(self.publish(job).json(), response.json())
        geometry = self.client.get(f'{self.prefix}spools/', {'project_id': self.project.pk, 'includeModel': 'true'})
        self.assertEqual(geometry.status_code, 200, geometry.content)
        self.assertGreater(len(geometry.json()['spools'][0]['components'][0]['id']), 255)
