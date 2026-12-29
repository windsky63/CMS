import json

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from pipecloud.models import BusinessTable, BusinessTableRow, BusinessTableLink, Project
from pipecloud.services import business_table_storage as storage
from platform_core import files
from platform_core.context import Context
from platform_core.models import Event, FileVersion, Job, RecordRevision, StoredFile
from . import arrival_queries, model_publication, model_queries
from .models import ArrivalImport
from .services import Repository
from . import test_arrivals as fixtures


class ArrivalFileQueryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser('arrival-list-query')
        self.project = Project.objects.create(project_name='Arrival list query')
        self.ctx = Context(self.user, self.project)
        for index in range(7):
            item = StoredFile.objects.create(project=self.project, name=f'arrival-{index}.xlsx')
            FileVersion.objects.create(file=item, number=1, name=item.name, size=index + 1,
                                       sha256='0' * 64, storage_key=f'arrival-query/{index}')
            ArrivalImport.objects.create(project=self.project, file=item, actor=self.user,
                                         source_key=f'arrival-query-{index}', digest=str(index))

    def test_file_list_loads_version_one_in_a_single_batch(self):
        with self.assertNumQueries(2):
            result = arrival_queries.files(self.ctx)
        self.assertEqual(result['total'], 7)
        self.assertEqual([item['size'] for item in result['files']], list(range(7, 0, -1)))

    def test_missing_original_version_still_fails(self):
        FileVersion.objects.all().delete()
        with self.assertRaises(FileVersion.DoesNotExist):
            arrival_queries.files(self.ctx)


class ModelPublicationQueryTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def parsed_job(self, count):
        ctx = Context(self.user, self.project)
        source = files.upload(ctx, SimpleUploadedFile(f'line-{count}.pcf', b'PCF'))
        components = [{'id': f'weld-{index}', 'type': 'weld', 'pipelineId': 'LINE-100',
                       'pipelineName': 'LINE-100', 'weldNo': str(index)} for index in range(count)]
        result = files.upload(ctx, SimpleUploadedFile(f'model-{count}.json',
                              json.dumps({'model': {'components': components}}).encode()))
        return Job.objects.create(project=self.project, actor=self.user, kind='pcf_idf.parse',
                                  status='succeeded', run_after=timezone.now(),
                                  payload={'files': [{'id': source['id'], 'revision': source['revision'], 'unit': 'U'}],
                                           'options': {}},
                                  result={'files': [{'id': result['id'], 'revision': result['revision'],
                                                     'name': 'result.json'}]})

    def assert_publication(self, count, expected_inserts):
        ctx = Context(self.user, self.project)
        job = self.parsed_job(count)
        with CaptureQueriesContext(connection) as captured:
            result = model_publication.publish(ctx, {'job_id': job.pk})
        inserts = [query for query in captured.captured_queries
                   if query['sql'].startswith(f'INSERT INTO `{BusinessTableRow._meta.db_table}`')]
        print(f'Model publish: components={count}, statements={len(captured)}, record_inserts={len(inserts)}')
        self.assertEqual(len(inserts), expected_inserts)
        self.assertEqual(result['componentCount'], count)
        components = Repository(self.project, self.user, 'IdfComponent')
        welds = Repository(self.project, self.user, 'IdfWeldLookup')
        self.assertEqual(components.table.rows.count(), count)
        self.assertEqual(welds.table.rows.count(), count)
        self.assertEqual(BusinessTableLink.objects.filter(source__table=welds.table,
                                                         field=welds.binding['fields']['component']).count(), count)
        self.assertEqual(RecordRevision.objects.filter(source='pipecloud.models.publish').count(), 5 + 2 * count)
        self.assertEqual(Event.objects.filter(name='record.created', payload__table_id__in=[components.table.pk, welds.table.pk]).count(), 2 * count)
        self.assertEqual(model_publication.publish(ctx, {'job_id': job.pk}), result)
        return len(captured)

    def test_publication_batches_component_and_weld_index_records(self):
        self.assert_publication(6, 7)

    def test_publication_crosses_two_hundred_component_boundary(self):
        self.assert_publication(205, 9)

    def test_spools_filters_component_reads_to_the_latest_ready_model(self):
        job = self.parsed_job(1)
        ctx = Context(self.user, self.project)
        published = model_publication.publish(ctx, {'job_id': job.pk})
        parser_jobs = Repository(self.project, self.user, 'ParserJob')
        latest_job = parser_jobs.rows()[0]['values']
        latest_job.update(record_key='latest-job', job_id='latest-job')
        parser_jobs.save(latest_job, schema_revision=parser_jobs.table.revision,
                         source='pipecloud.models.publish')
        versions = Repository(self.project, self.user, 'IdfModelVersion')
        versions.save({'record_key': 'latest-model', 'job': 'latest-job', 'status': 'ready',
                       'part_count': 0, 'component_count': 0, 'weld_count': 0},
                      schema_revision=versions.table.revision, source='pipecloud.models.publish')
        component_table = Repository(self.project, self.user, 'IdfComponent').table
        with CaptureQueriesContext(connection) as captured:
            result = model_queries.spools(ctx, {})
        component_queries = [query['sql'] for query in captured.captured_queries
                             if query['sql'].startswith('SELECT')
                             and f'FROM `{BusinessTableRow._meta.db_table}`' in query['sql']
                             and f'`table_id` = {component_table.pk}' in query['sql']]
        self.assertEqual(len(component_queries), 1)
        self.assertIn('latest-model', component_queries[0])
        self.assertEqual(result['modelFile'], 'latest-model')
        self.assertEqual(result['spools'], [])
