from django.test import SimpleTestCase, TransactionTestCase

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.applications import create_application
from platform_core.job_worker import run_one
from platform_core.models import Job
from . import test_arrivals as arrivals, test_material_locking as material
from .services import Repository


class PlanStatusContractTests(SimpleTestCase):
    def test_execution_statuses_use_boolean_fields_in_every_business_role(self):
        from .services import templates
        keys = {'material_arrival_status', 'material_anti_corrosion_status', 'material_cutting_status', 'completed_flag'}
        for role, spec in templates().items():
            for field in spec['fields']:
                if field['key'] in keys:
                    with self.subTest(role=role, field=field['key']):
                        self.assertEqual(field['type'], 'boolean')


class PlanStageIntegrationTests(TransactionTestCase):
    setUp = arrivals.ArrivalIntegrationTests.setUp
    file = arrivals.ArrivalIntegrationTests.file
    upload = arrivals.ArrivalIntegrationTests.upload
    seed = material.MaterialLockingIntegrationTests.seed
    submit = material.MaterialLockingIntegrationTests.submit

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def job(self, kind, payload):
        response = self.submit(kind, payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        result = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(result.status, 'succeeded', result.error)
        return result.result

    def prepare(self):
        self.seed()
        self.job('material_lock', {})
        self.job('preschedule', {'operation': 'weld-pre-schedule', 'options': {}})

    def generate(self, operation='cutting-schedule'):
        return self.job('plan', {'operation': operation, 'options': {
            'weldStartDate': '2026-12-23', 'targetDiameter': 100, 'ordersPerDay': 1, 'maxDays': 1,
        }})

    def post(self, action, body, project=None):
        return self.client.post(f'{self.prefix}schedule/stage/{action}/?project_id={(project or self.project).pk}', body, content_type='application/json')

    def test_cutting_generation_preview_confirmation_are_separate_and_idempotent(self):
        self.prepare()
        before_stock = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        result = self.generate()
        self.assertTrue(result['stageToken'])
        self.assertTrue(result['stagedFiles'])
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').table.rows.count(), 0)
        preview = self.client.get(f'{self.prefix}schedule/stage/file/', {
            'project_id': self.project.pk, 'stageToken': result['stageToken'], 'path': result['stagedFiles'][0]['path'],
        })
        self.assertEqual(preview.status_code, 200, preview.content)
        self.assertTrue(preview.json()['rows'])
        first = self.post('commit', {'stageToken': result['stageToken']})
        self.assertEqual(first.status_code, 200, first.content)
        count = Repository(self.project, self.user, 'WeldingPlanRow').table.rows.count()
        self.assertGreater(count, 0)
        self.assertIs(Repository(self.project, self.user, 'WeldingPlanRow').rows()[0]['values']['completed_flag'], False)
        self.assertEqual(self.post('commit', {'stageToken': result['stageToken']}).status_code, 200)
        self.assertEqual(Repository(self.project, self.user, 'WeldingPlanRow').table.rows.count(), count)
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').rows()[0]['values']['plan_key'], 'cutting')
        self.assertEqual(Repository(self.project, self.user, 'PipeMaterialRow').rows(), before_stock)

    def test_changed_input_rejects_entire_confirmation_without_plan_writes(self):
        self.prepare()
        result = self.generate()
        repo = Repository(self.project, self.user, 'WeldLibraryRow')
        row = repo.rows()[0]
        repo.save({'priority': 2}, row_id=row['id'], revision=row['revision'], schema_revision=repo.table.revision)
        response = self.post('commit', {'stageToken': result['stageToken']})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').table.rows.count(), 0)
        self.assertEqual(Repository(self.project, self.user, 'WeldingPlanRow').table.rows.count(), 0)

    def test_discarded_and_foreign_stages_cannot_be_committed(self):
        self.prepare()
        result = self.generate()
        other = create_application(self.user, '另一施工项目', 'pipecloud')
        self.assertIn(self.post('commit', {'stageToken': result['stageToken']}, other).status_code, (400, 404))
        self.assertEqual(self.post('discard', {'stageTokens': [result['stageToken']]}).status_code, 200)
        self.assertEqual(self.post('discard', {'stageTokens': [result['stageToken']]}).status_code, 200)
        self.assertEqual(self.post('commit', {'stageToken': result['stageToken']}).status_code, 400)

    def test_future_schedule_does_not_mark_execution_complete_or_consume_stock(self):
        self.prepare()
        stock = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        result = self.generate('future-schedule')
        self.assertEqual(self.post('commit', {'stageToken': result['stageToken']}).status_code, 200)
        plans = Repository(self.project, self.user, 'PlanRecord').rows()
        self.assertEqual({row['values']['plan_key'] for row in plans}, {'cutting', 'welding'})
        weld = Repository(self.project, self.user, 'WeldLibraryRow').rows()[0]
        self.assertFalse(weld['values']['material_cutting_status'])
        self.assertFalse(weld['values']['completed_flag'])
        self.assertEqual(Repository(self.project, self.user, 'PipeMaterialRow').rows(), stock)

    def test_welding_plan_uses_completed_cutting_candidates(self):
        self.prepare()
        repo = Repository(self.project, self.user, 'WeldLibraryRow')
        row = repo.rows()[0]
        repo.save({'material_cutting_status': True}, row_id=row['id'], revision=row['revision'], schema_revision=repo.table.revision)
        self.job('preschedule', {'operation': 'welding-pre-schedule', 'options': {}})
        result = self.generate('auto-weld-schedule')
        self.assertEqual(self.post('commit', {'stageToken': result['stageToken']}).status_code, 200)
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').rows()[0]['values']['plan_key'], 'welding')

    def test_anti_corrosion_commission_stages_material_and_weld_orders(self):
        from io import BytesIO
        from openpyxl import load_workbook
        from django.core.files.uploadedfile import SimpleUploadedFile
        ordinary_file = self.file
        def coated_file():
            content = ordinary_file()
            book = load_workbook(content)
            book.active.cell(2, 10).value = 'PA'
            output = BytesIO()
            book.save(output)
            return SimpleUploadedFile('anti-arrival.xlsx', output.getvalue())
        self.file = coated_file
        self.seed()
        welds = Repository(self.project, self.user, 'WeldLibraryRow')
        row = welds.rows()[0]
        welds.save({'material_paint_1': 'A1'}, row_id=row['id'], revision=row['revision'], schema_revision=welds.table.revision)
        self.job('material_lock', {})
        pre = self.job('preschedule', {'operation': 'anti-corrosion-pre-schedule', 'options': {}})
        self.assertEqual(pre['pre_schedule_weld_count'], 1)
        result = self.generate('anti-corrosion-schedule')
        self.assertEqual(len(result['stagedFiles']), 2)
        response = self.post('commit', {'stageToken': result['stageToken']})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertGreater(Repository(self.project, self.user, 'AntiCorrosionMaterialOrderRow').table.rows.count(), 0)
        self.assertFalse(Repository(self.project, self.user, 'WeldLibraryRow').rows()[0]['values']['material_anti_corrosion_status'])
