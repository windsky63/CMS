from copy import deepcopy
from datetime import date
from unittest.mock import patch

from django.test import TransactionTestCase
from . import test_plan_stages as stage_fixtures
from .services import Repository


class PlanExecutionTests(TransactionTestCase):
    setUp = stage_fixtures.PlanStageIntegrationTests.setUp
    file = stage_fixtures.PlanStageIntegrationTests.file
    upload = stage_fixtures.PlanStageIntegrationTests.upload
    seed = stage_fixtures.PlanStageIntegrationTests.seed
    submit = stage_fixtures.PlanStageIntegrationTests.submit
    job = stage_fixtures.PlanStageIntegrationTests.job
    prepare = stage_fixtures.PlanStageIntegrationTests.prepare
    generate = stage_fixtures.PlanStageIntegrationTests.generate
    post = stage_fixtures.PlanStageIntegrationTests.post

    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage as storage
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def published(self):
        self.prepare()
        result = self.generate()
        self.assertEqual(self.post('commit', {'stageToken': result['stageToken']}).status_code, 200)
        plan = Repository(self.project, self.user, 'PlanRecord').rows()[0]
        self.params = {'project_id': self.project.pk, 'planFolder': plan['values']['plan_folder'],
                       'file': '下料排产单.xlsx'}
        return plan

    def read_file(self):
        response = self.client.get(f'{self.prefix}plans/cutting/file/', self.params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def save_file(self, payload):
        from urllib.parse import urlencode
        return self.client.post(f'{self.prefix}plans/cutting/file/save/?{urlencode(self.params)}', payload,
                                content_type='application/json')

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_today_completion_syncs_all_statuses_without_consuming_stock(self, _today):
        self.published()
        listing = self.client.get(f'{self.prefix}plans/cutting/', {'project_id': self.project.pk})
        self.assertEqual(listing.status_code, 200, listing.content)
        self.assertEqual(len(listing.json()['sources'][0]['todayPlans']), 1)
        payload = self.read_file()
        before_stock = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        for row in payload['rows']:
            row['材料下料状态'] = True
        saved = self.save_file(payload)
        self.assertEqual(saved.status_code, 200, saved.content)
        for role in ('WeldLibraryRow', 'WeldStatusRow', 'MasterScheduleRow'):
            self.assertIs(Repository(self.project, self.user, role).rows()[0]['values']['material_cutting_status'], True)
        self.assertEqual(Repository(self.project, self.user, 'PipeMaterialRow').rows(), before_stock)
        dashboard = self.client.get(f'{self.prefix}cutting/dashboard/', {'project_id': self.project.pk})
        self.assertEqual(dashboard.status_code, 200, dashboard.content)
        self.assertEqual(dashboard.json()['todayWeldCount'], 1)
        self.assertEqual(self.save_file(payload).status_code, 400)
        payload = self.read_file()
        self.assertEqual(self.save_file(payload).status_code, 200)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_readonly_fields_and_row_injection_rejected_atomically(self, _today):
        self.published()
        payload = self.read_file()
        original = deepcopy(payload)
        payload['rows'][0]['库序号'] = 'another-weld'
        self.assertEqual(self.save_file(payload).status_code, 400)
        self.assertEqual(self.read_file()['version'], original['version'])
        payload = deepcopy(original)
        payload['rows'].append(deepcopy(payload['rows'][0]))
        self.assertEqual(self.save_file(payload).status_code, 400)
        payload = deepcopy(original)
        payload['rows'][0]['材料下料状态'] = 'true'
        self.assertEqual(self.save_file(payload).status_code, 400)

    def test_future_and_history_are_readonly_even_with_valid_version(self):
        self.published()
        payload = self.read_file()
        for business_date in (date(2026, 12, 22), date(2026, 12, 24)):
            with patch('django.utils.timezone.localdate', return_value=business_date):
                self.assertEqual(self.save_file(payload).status_code, 400)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_welding_consumes_locked_material_once_and_rejects_undo(self, _today):
        from decimal import Decimal
        from urllib.parse import urlencode
        self.published()
        payload = self.read_file()
        for row in payload['rows']:
            row['材料下料状态'] = True
        self.assertEqual(self.save_file(payload).status_code, 200)
        self.job('preschedule', {'operation': 'welding-pre-schedule', 'options': {}})
        stage = self.generate('auto-weld-schedule')
        self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)
        plans = Repository(self.project, self.user, 'PlanRecord').rows()
        plan = next(row for row in plans if row['values']['plan_key'] == 'welding')
        params = {'project_id': self.project.pk, 'planFolder': plan['values']['plan_folder'], 'file': '管段焊口表.xlsx'}
        url = f'{self.prefix}plans/welding/file/'
        payload = self.client.get(url, params).json()
        inventory = Repository(self.project, self.user, 'PipeMaterialRow')
        before = inventory.rows()[0]
        for row in payload['rows']:
            row['材料焊接状态'] = True
        response = self.client.post(url + 'save/?' + urlencode(params), payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        after = inventory.rows()[0]
        self.assertGreater(Decimal(after['values']['used_qty']), Decimal(before['values']['used_qty']))
        self.assertEqual(Decimal(after['values']['locked_qty']) + Decimal(after['values']['used_qty']),
                         Decimal(before['values']['locked_qty']) + Decimal(before['values']['used_qty']))
        payload = self.client.get(url, params).json()
        response = self.client.post(url + 'save/?' + urlencode(params), payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(inventory.rows()[0], after)
        payload = response.json()
        payload['rows'][0]['材料焊接状态'] = False
        self.assertEqual(self.client.post(url + 'save/?' + urlencode(params), payload, content_type='application/json').status_code, 400)

    def test_date_move_updates_all_structured_dates_and_checks_revision(self):
        plan = self.published()
        url = f'{self.prefix}plans/cutting/move/?project_id={self.project.pk}'
        body = {'recordId': plan['id'], 'revision': plan['revision'], 'targetDate': '20261224'}
        response = self.client.post(url, body, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.client.post(url, body, content_type='application/json').status_code, 400)
        master = Repository(self.project, self.user, 'MasterScheduleRow').rows()[0]
        self.assertEqual(master['values']['cut_date'], '20261224')
        self.params['planFolder'] = '20261224'
        payload = self.read_file()
        self.assertEqual(payload['rows'][0]['计划日期'], '20261224')

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_completed_plan_cannot_be_moved_and_generic_form_cannot_bypass_completion(self, _today):
        from platform_core.record_context import mutation
        from pipecloud.services import business_tables
        from django.core.exceptions import ValidationError
        plan = self.published()
        payload = self.read_file()
        for row in payload['rows']:
            row['材料下料状态'] = True
        self.assertEqual(self.save_file(payload).status_code, 200)
        plan = Repository(self.project, self.user, 'PlanRecord').rows()[0]
        response = self.client.post(f'{self.prefix}plans/cutting/move/?project_id={self.project.pk}',
                                   {'recordId': plan['id'], 'revision': plan['revision'], 'targetDate': '20261224'},
                                   content_type='application/json')
        self.assertEqual(response.status_code, 400)
        repo = Repository(self.project, self.user, 'WeldingPlanRow')
        row = repo.table.rows.first()
        with mutation(self.user, self.project, source='http'), self.assertRaises(ValidationError):
            business_tables.save_row(self.project, repo.table.pk, {'revision': row.revision,
                'schemaRevision': repo.table.revision, 'values': {**row.values, repo.binding['fields']['material_cutting_status']: False}}, row.pk)

    def test_withdraw_preserves_original_source_and_allows_regeneration(self):
        plan = self.published()
        url = f'{self.prefix}plans/cutting/delete/?project_id={self.project.pk}'
        response = self.client.post(url, {'recordId': plan['id'], 'revision': plan['revision']}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(Repository(self.project, self.user, 'PlanRecord').rows(), [])
        self.assertEqual(Repository(self.project, self.user, 'WeldingPlanRow').rows(), [])
        self.assertTrue(any(row['values']['source_type'] == 'withdrawn-plan' for row in Repository(self.project, self.user, 'DataSourceFile').rows()))
        stage = self.generate()
        self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_patch_import_validates_boolean_but_does_not_save_until_confirmation(self, _today):
        from io import BytesIO
        from urllib.parse import urlencode
        from openpyxl import Workbook
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.published()
        payload = self.read_file()
        book = Workbook(); book.active.append(['库序号', '材料下料状态']); book.active.append(['W-001', 'True'])
        stream = BytesIO(); book.save(stream)
        url = f'{self.prefix}plans/cutting/file/import/?{urlencode(self.params)}'
        response = self.client.post(url, {'file': SimpleUploadedFile('patch.xlsx', stream.getvalue()), 'sheet': payload['sheet'], 'version': payload['version']})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIs(response.json()['rows'][0]['材料下料状态'], True)
        self.assertFalse(Repository(self.project, self.user, 'WeldLibraryRow').rows()[0]['values']['material_cutting_status'])

    def test_generic_form_and_plugin_record_api_cannot_forge_completed_status(self):
        from django.core.exceptions import ValidationError
        from pipecloud.services import business_tables
        from platform_core.record_context import mutation
        repo = Repository(self.project, self.user, 'WeldStatusRow')
        row = repo.save({'library_seq': 'W-001', 'completed_flag': False}, schema_revision=repo.table.revision)
        with mutation(self.user, self.project, source='http'), self.assertRaises(ValidationError):
            business_tables.save_row(self.project, repo.table.pk, {'revision': row.revision,
                'schemaRevision': repo.table.revision, 'values': {**row.values, repo.binding['fields']['completed_flag']: True}}, row.pk)
        response = self.client.post(f'/api/pipecloud/pipecloud/WeldStatusRow/records/?project_id={self.project.pk}',
            {'schemaRevision': repo.table.revision, 'records': [{'id': row.pk, 'revision': row.revision, 'values': {'completed_flag': True}}]}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        sources = Repository(self.project, self.user, 'DataSourceFile')
        sources.save({'record_key': 'protected-plan', 'source_type': 'plan', 'source_key': 'protected-plan',
                      'display_name': '计划', 'relative_path': 'erp://plan'}, schema_revision=sources.table.revision)
        plans = Repository(self.project, self.user, 'WeldingPlanRow')
        planned = plans.save({'source_file': 'protected-plan', 'library_seq': 'W-001', 'completed_flag': False},
                             schema_revision=plans.table.revision, source='pipecloud.plan')
        response = self.client.post(f'/api/pipecloud/pipecloud/WeldingPlanRow/records/?project_id={self.project.pk}',
            {'schemaRevision': plans.table.revision, 'records': [{'id': planned.pk, 'revision': planned.revision,
                'values': {'completed_flag': True}}]}, content_type='application/json')
        self.assertEqual(response.status_code, 400)

    def test_discarded_stage_file_can_be_cleaned_without_losing_audit(self):
        from datetime import timedelta
        from django.utils import timezone
        from platform_core import files
        from platform_core.models import StoredFile
        from .models import PlanStage
        self.prepare()
        result = self.generate()
        stage = PlanStage.objects.get(pk=result['stageToken'])
        self.assertEqual(self.post('discard', {'stageTokens': [str(stage.pk)]}).status_code, 200)
        StoredFile.objects.filter(pk=stage.file_id).update(deleted_at=timezone.now() - timedelta(days=31))
        self.assertEqual(files.cleanup(), 1)
        stage.refresh_from_db()
        self.assertIsNone(stage.file_id)
        self.assertEqual(stage.status, 'discarded')

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_welding_before_coating_can_consume_uncoated_locked_stock(self, _today):
        from io import BytesIO
        from openpyxl import load_workbook
        from django.core.files.uploadedfile import SimpleUploadedFile
        from platform_core.context import Context
        from .services import save_sequence
        original = self.file
        def anti_file():
            book = load_workbook(original()); book.active.cell(2, 10).value = 'PA'
            stream = BytesIO(); book.save(stream)
            return SimpleUploadedFile('anti.xlsx', stream.getvalue())
        self.file = anti_file
        self.seed()
        welds = Repository(self.project, self.user, 'WeldLibraryRow'); weld = welds.rows()[0]
        welds.save({'material_paint_1': 'A1'}, row_id=weld['id'],
                   revision=weld['revision'], schema_revision=welds.table.revision)
        save_sequence(Context(self.user, self.project), {'sequence': 'welding_before_coating', 'revision': 0})
        self.job('material_lock', {})
        weld = welds.rows()[0]
        welds.save({'material_cutting_status': True}, row_id=weld['id'], revision=weld['revision'], schema_revision=welds.table.revision)
        self.job('preschedule', {'operation': 'welding-pre-schedule', 'options': {}})
        stage = self.generate('auto-weld-schedule')
        self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)
        from urllib.parse import urlencode
        plan = Repository(self.project, self.user, 'PlanRecord').rows()[0]['values']
        params = {'project_id': self.project.pk, 'planFolder': plan['plan_folder'], 'file': '管段焊口表.xlsx'}
        url = f'{self.prefix}plans/welding/file/'
        payload = self.client.get(url, params).json()
        for row in payload['rows']:
            row['材料焊接状态'] = True
        response = self.client.post(url + 'save/?' + urlencode(params), payload, content_type='application/json')
        self.assertEqual(response.status_code, 200, f'{response.content!r}; stock=' + str([
            {key: row['values'].get(key) for key in ('pipe_no', 'locked_qty', 'coated_locked_qty', 'uncoated_locked_qty', 'used_qty')}
            for row in Repository(self.project, self.user, 'PipeMaterialRow').rows()]) + '; details=' + str([
            {key: row['values'].get(key) for key in ('material_type', 'matched_qty', 'match_note')}
            for row in Repository(self.project, self.user, 'MaterialMatchDetailRow').rows()]))
        stocks = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        from decimal import Decimal
        self.assertGreater(sum(Decimal(row['values']['used_qty'] or 0) for row in stocks), 0)

    @patch('django.utils.timezone.localdate', return_value=date(2026, 12, 23))
    def test_no_fixed_order_supports_coating_before_and_after_welding_in_one_application(self, _today):
        from io import BytesIO
        from openpyxl import load_workbook
        from django.core.files.uploadedfile import SimpleUploadedFile
        from platform_core.context import Context
        from .services import save_sequence
        from urllib.parse import urlencode
        original = self.file
        def anti_file(name='anti.xlsx', code='P-001', quantity=12):
            book = load_workbook(original(name, code, quantity)); book.active.cell(2, 10).value = 'PA'
            stream = BytesIO(); book.save(stream)
            return SimpleUploadedFile(name, stream.getvalue())
        self.file = anti_file
        self.seed()
        self.assertEqual(self.upload(anti_file('second.xlsx', 'P-002')).status_code, 200)
        welds = Repository(self.project, self.user, 'WeldLibraryRow'); first = welds.rows()[0]
        welds.save({'material_paint_1': 'A1'}, row_id=first['id'], revision=first['revision'], schema_revision=welds.table.revision)
        clone = {key: value for key, value in welds.rows()[0]['values'].items() if key != 'record_key'}
        clone.update(library_seq='W-002', pipeline='LINE2', material_code_1='P-002')
        welds.save(clone, schema_revision=welds.table.revision)
        save_sequence(Context(self.user, self.project), {'sequence': 'no_fixed_order', 'revision': 0})
        self.job('material_lock', {})
        for row in welds.rows():
            welds.save({'material_cutting_status': True}, row_id=row['id'], revision=row['revision'], schema_revision=welds.table.revision)

        def complete(key, filename, label):
            plan = next(row['values'] for row in reversed(Repository(self.project, self.user, 'PlanRecord').rows()) if row['values']['plan_key'] == key)
            params = {'project_id': self.project.pk, 'planFolder': plan['plan_folder'], 'file': filename}
            url = f'{self.prefix}plans/{key}/file/'
            initial = self.client.get(url, params).json()
            for sheet in initial['sheets']:
                payload = self.client.get(url, {**params, 'sheet': sheet}).json()
                for row in payload['rows']:
                    row[label] = row['委托面积'] if key == 'anti-corrosion' else True
                response = self.client.post(url + 'save/?' + urlencode(params), payload, content_type='application/json')
                self.assertEqual(response.status_code, 200, response.content)

        def coating(seq, day):
            self.job('preschedule', {'operation': 'anti-corrosion-pre-schedule', 'options': {}})
            stage = self.job('plan', {'operation': 'anti-corrosion-schedule', 'options': {
                'weldStartDate': day, 'commissionArea': 100, 'selectionMode': 'manual', 'selectedLibrarySeqs': [seq], 'maxDays': 1}})
            self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)
            complete('anti-corrosion', '防腐材料单.xlsx', '已完成面积')

        coating('W-001', '2026-12-23')
        before = {row['values']['library_seq']: row['values'] for row in welds.rows()}
        self.assertTrue(before['W-001']['material_anti_corrosion_status'])
        self.assertFalse(before['W-002']['material_anti_corrosion_status'])
        self.job('preschedule', {'operation': 'welding-pre-schedule', 'options': {}})
        stage = self.generate('auto-weld-schedule')
        self.assertEqual(self.post('commit', {'stageToken': stage['stageToken']}).status_code, 200)
        complete('welding', '管段焊口表.xlsx', '材料焊接状态')
        stock = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        with patch('django.utils.timezone.localdate', return_value=date(2026, 12, 24)):
            coating('W-002', '2026-12-24')
        from decimal import Decimal
        self.assertEqual([row['values']['used_qty'] for row in stock],
                         [row['values']['used_qty'] for row in Repository(self.project, self.user, 'PipeMaterialRow').rows()])
        self.assertTrue(all(row['values']['completed_flag'] and row['values']['material_anti_corrosion_status'] for row in welds.rows()))
