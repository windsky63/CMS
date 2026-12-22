from . import test_arrivals as fixtures
from django.test import TransactionTestCase
from .services import Repository
from platform_core.context import Context
from platform_core.job_worker import run_one
from platform_core.models import Job


class MaterialLockingIntegrationTests(TransactionTestCase):
    setUp = fixtures.ArrivalIntegrationTests.setUp
    file = fixtures.ArrivalIntegrationTests.file
    upload = fixtures.ArrivalIntegrationTests.upload

    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage as storage
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        super().tearDown()
    def submit(self, kind, payload):
        return self.client.post(f'/api/pipecloud/platform/jobs/?project_id={self.project.pk}',
                                {'kind': 'pipecloud.' + kind, 'payload': payload}, content_type='application/json')

    def seed(self):
        self.assertEqual(self.upload(self.file()).status_code, 200)
        source = Repository(self.project, self.user, 'DataSourceFile')
        source.save({'record_key': 'weld-source', 'source_type': 'library', 'source_key': 'weld-library',
                     'display_name': '预制焊口库', 'relative_path': 'erp://library/weld-library'}, schema_revision=source.table.revision)
        welds = Repository(self.project, self.user, 'WeldLibraryRow')
        welds.save({'source_file': 'weld-source', 'library_seq': 'W-001', 'unit': 'U1', 'pipeline': 'LINE1',
                    'segment_no': 'S1', 'weld_no_start': 'P1', 'weld_no_final': 'P2', 'diameter': '12',
                    'material_mark_1': 'P', 'material_code_1': 'P-001', 'quantity_1': '2', 'material_paint_1': '/',
                    'welding_mode': '手工焊', 'priority': 1}, schema_revision=welds.table.revision)

    def test_match_lock_and_release_preserve_inventory_and_arrival_reversal(self):
        from decimal import Decimal
        self.seed()
        response = self.submit('material_lock', {'selectionMode': 'auto', 'onlyAutoWeld': False})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        pipe = Repository(self.project, self.user, 'PipeMaterialRow')
        before = pipe.rows()[0]
        self.assertGreater(Decimal(before['values']['locked_qty']), 0)
        self.assertLess(Decimal(before['values']['remaining_length']), 6)
        repeated = self.submit('material_lock', {'selectionMode': 'auto', 'onlyAutoWeld': False})
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(run_one())
        repeated_job = Job.objects.get(pk=repeated.json()['job']['id'])
        self.assertEqual(repeated_job.status, 'succeeded', repeated_job.error)
        self.assertEqual(Decimal(pipe.rows()[0]['values']['locked_qty']), Decimal(before['values']['locked_qty']))
        query = self.client.get(f'{self.prefix}material-locking/pre-schedule/?project_id={self.project.pk}')
        self.assertEqual(query.status_code, 200, query.content)
        self.assertEqual(query.json()['rows'][0]['库序号'], 'W-001')
        chart = self.client.get(f'{self.prefix}cutting/visualization/?project_id={self.project.pk}')
        self.assertEqual(chart.status_code, 200, chart.content)
        self.assertEqual(chart.json()['rows'][0]['cutCount'], 1)
        response = self.client.post(f'{self.prefix}material-locking/release/?project_id={self.project.pk}',
                                    {'selectedLibrarySeqs': ['W-001']}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        after = pipe.rows()[0]
        self.assertEqual(after['id'], before['id'])
        self.assertEqual(Decimal(after['values']['locked_qty']), 0)
        self.assertEqual(Decimal(after['values']['remaining_length']), 6)

    def test_preschedules_use_existing_statuses_without_consuming_stock_again(self):
        self.seed()
        def run(operation):
            response = (self.submit('material_lock', {}) if operation == 'material-locking'
                        else self.submit('preschedule', {'operation': operation, 'options': {}}))
            self.assertEqual(response.status_code, 200, response.content)
            self.assertTrue(run_one())
            result = Job.objects.get(pk=response.json()['job']['id'])
            self.assertEqual(result.status, 'succeeded', result.error)
            return result
        run('material-locking')
        pipe = Repository(self.project, self.user, 'PipeMaterialRow')
        inventory = [row['values'] for row in pipe.rows()]
        self.assertEqual(run('weld-pre-schedule').result['pre_schedule_count'], 1)
        result = self.client.get(f'{self.prefix}cutting/pre-schedule/?project_id={self.project.pk}')
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['rows'][0]['库序号'], 'W-001')
        weld = Repository(self.project, self.user, 'WeldLibraryRow'); row = weld.rows()[0]
        weld.save({'material_cutting_status': True}, row_id=row['id'], revision=row['revision'], schema_revision=weld.table.revision)
        self.assertEqual(run('welding-pre-schedule').result['pre_schedule_count'], 1)
        self.assertEqual(run('anti-corrosion-pre-schedule').result['pre_schedule_weld_count'], 0)
        self.assertEqual([row['values'] for row in pipe.rows()], inventory)

    def test_input_change_is_rejected_before_stock_write(self):
        from django.core.exceptions import ValidationError
        from . import form_frames
        self.seed()
        with self.assertRaisesMessage(ValidationError, '业务数据已变化'):
            with form_frames.session(Context(self.user, self.project)):
                form_frames._model_dataframe('WeldLibraryRow', self.project)
                weld = Repository(self.project, self.user, 'WeldLibraryRow'); row = weld.rows()[0]
                weld.save({'quantity_1': '3'}, row_id=row['id'], revision=row['revision'], schema_revision=weld.table.revision)
                with form_frames.transaction.atomic():
                    self.fail('Stale input must never enter the stock write block')
        self.assertEqual(Repository(self.project, self.user, 'PipeMaterialRow').rows()[0]['values']['stock_qty'], '6.0')
