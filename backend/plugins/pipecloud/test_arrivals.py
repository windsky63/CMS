from io import BytesIO
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from openpyxl import Workbook
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.applications import create_application
from .services import Repository


class ArrivalIntegrationTests(TransactionTestCase):
    def setUp(self):
        directory = TemporaryDirectory(); self.addCleanup(directory.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=directory.name); override.enable(); self.addCleanup(override.disable)
        self.user = get_user_model().objects.create_superuser('arrival_admin', '', 'Test-password-973482')
        self.project = create_application(self.user, '到货项目', 'pipecloud')
        self.client.force_login(self.user)
        self.prefix = '/api/pipecloud/pipecloud/business/'

    def tearDown(self):
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        super().tearDown()

    def file(self, name='arrival.xlsx', code='P-001', quantity=12):
        book = Workbook(); sheet = book.active
        sheet.append(['材料代码（NCC文本）', '发货数量（米/根）', '实际到货数量', '管子支数', '材料分类', '名称', '规格', '壁厚', '单位', '是否需防腐'])
        sheet.append([code, quantity, quantity, 2, '直管', '管子', '114', '6', '米', '否'])
        content = BytesIO(); book.save(content)
        return SimpleUploadedFile(name, content.getvalue())

    def upload(self, file):
        return self.client.post(f'{self.prefix}uploads/arrival-order/?project_id={self.project.pk}', {'files': file})

    def test_arrival_import_updates_stock_and_refuses_renamed_duplicate(self):
        file = self.file(); raw = file.read(); file.seek(0)
        response = self.upload(file)
        self.assertEqual(response.status_code, 200, response.content)
        repo = Repository(self.project, self.user, 'PipeMaterialRow')
        rows = repo.rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual([row['values']['stock_qty'] for row in rows], ['6.0', '6.0'])
        duplicate = self.upload(SimpleUploadedFile('renamed.xlsx', raw))
        self.assertEqual(duplicate.status_code, 400, duplicate.content)
        self.assertEqual(len(repo.rows()), 2)

    def test_new_arrival_does_not_renumber_old_pipes_and_withdrawal_allows_reimport(self):
        file = self.file(); raw = file.read(); file.seek(0)
        first = self.upload(file)
        self.assertEqual(first.status_code, 200, first.content)
        receipt = first.json()['file']['receiptId']
        original = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        second = self.upload(self.file('second.xlsx', 'P-002', 20))
        self.assertEqual(second.status_code, 200, second.content)
        rows = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        self.assertEqual([(r['id'], r['values']['pipe_no']) for r in rows[:2]], [(r['id'], r['values']['pipe_no']) for r in original])
        result = self.client.post(f'{self.prefix}arrival/imports/{receipt}/withdraw/?project_id={self.project.pk}', {}, content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        rows = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        self.assertEqual([row['values']['stock_qty'] for row in rows[:2]], ['0.0', '0.0'])
        self.assertEqual([row['values']['stock_qty'] for row in rows[2:]], ['10.0', '10.0'])
        reimport = self.upload(SimpleUploadedFile('arrival.xlsx', raw))
        self.assertEqual(reimport.status_code, 200, reimport.content)
        rows = Repository(self.project, self.user, 'PipeMaterialRow').rows()
        self.assertEqual([row['values']['pipe_no'] for row in rows], ['1', '2', '3', '4', '5', '6'])

    def test_posted_stock_and_ledger_cannot_be_edited_through_generic_forms(self):
        response = self.upload(self.file())
        self.assertEqual(response.status_code, 200, response.content)
        from django.core.exceptions import ValidationError
        repo = Repository(self.project, self.user, 'PipeMaterialRow'); row = repo.rows()[0]
        with self.assertRaises(ValidationError):
            repo.save({'stock_qty': '999'}, row_id=row['id'], revision=row['revision'], schema_revision=repo.table.revision)
        ledger = Repository(self.project, self.user, 'MaterialStockMovement'); row = ledger.rows()[0]
        with self.assertRaises(ValidationError):
            ledger.save({'quantity_delta': '999'}, row_id=row['id'], revision=row['revision'], schema_revision=ledger.table.revision)

    def test_locked_stock_blocks_withdrawal(self):
        response = self.upload(self.file())
        self.assertEqual(response.status_code, 200, response.content)
        repo = Repository(self.project, self.user, 'PipeMaterialRow'); row = repo.rows()[0]
        repo.save({'locked_qty': '1'}, row_id=row['id'], revision=row['revision'], schema_revision=repo.table.revision, source='pipecloud.inventory')
        result = self.client.post(f'{self.prefix}arrival/imports/{response.json()["file"]["receiptId"]}/withdraw/?project_id={self.project.pk}', {}, content_type='application/json')
        self.assertEqual(result.status_code, 400)
        self.assertEqual(repo.rows()[0]['values']['stock_qty'], '6.0')
