"""Opt-in checks against locally supplied project files; no fixtures enter Git."""
import json
import os
from io import BytesIO
from pathlib import Path
from unittest import skipUnless

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TransactionTestCase
from openpyxl import Workbook, load_workbook

from . import initialization, arrivals
from . import test_initialization as fixtures


FIXTURES = os.environ.get('ERP_PROJECT_FIXTURES')


@skipUnless(FIXTURES, '设置 ERP_PROJECT_FIXTURES 后验收本机项目全量输入文件')
class ProjectInputFilesTests(SimpleTestCase):
    def test_entire_initialization_workbook_and_all_arrival_files(self):
        root = Path(FIXTURES)
        source = next(root.glob('*.xlsx'))
        with source.open('rb') as content:
            sheets = initialization.read_workbook(content)
        rows = [row for values in sheets.values() for row in values]
        self.assertGreater(len(rows), 0)
        self.assertEqual(len({row['library_seq'] for row in rows}), len(rows))
        receipts = list(root.rglob('arrival/*.xlsx'))
        self.assertTrue(receipts)
        failures = []
        for path in receipts:
            try:
                with path.open('rb') as content:
                    self.assertTrue(arrivals.read_workbook(content))
            except Exception as error:
                failures.append({'file': str(path.relative_to(root)), 'error': str(error)})
        print(json.dumps({'initialization_rows':len(rows), 'arrival_files':len(receipts), 'failures':failures}, ensure_ascii=False), flush=True)
        # These supplied rows have quantity but no material identity. Rejecting
        # them is correct; never infer an adjacent material or silently skip them.
        expected = {'20260514.xlsx': '第 190 行材料代码为空', '20260526.xlsx': '第 138 行材料代码为空'}
        self.assertEqual({Path(item['file']).name for item in failures}, set(expected))
        for item in failures:
            self.assertIn(expected[Path(item['file']).name], item['error'])

    def test_every_idf_in_supported_batches(self):
        from plugins.pcf_idf.api import parse_files
        root = Path(FIXTURES)
        paths = sorted(root.rglob('*.idf'))
        self.assertTrue(paths)
        groups = {}
        for path in paths:
            groups.setdefault(path.parent, []).append(path)
        failures = []
        totals = {'files':len(paths), 'batches':0, 'components':0, 'materials':0, 'welds':0}
        for parent, files in groups.items():
            for offset in range(0, len(files), 100):
                batch = files[offset:offset+100]
                try:
                    result = parse_files(batch, '项目输入验收', units=[parent.name]*len(batch))
                    self.assertTrue(result['model']['components'])
                    totals['batches'] += 1
                    totals['components'] += len(result['model']['components'])
                    totals['materials'] += len(result['sheets']['材料表'])
                    totals['welds'] += len(result['sheets']['焊口表'])
                    print(json.dumps({'unit':parent.name, **totals}, ensure_ascii=False), flush=True)
                except Exception as error:
                    failures.append({'unit':parent.name,'offset':offset,'error':str(error)})
        print(json.dumps({'idf_totals':totals,'failures':failures}, ensure_ascii=False), flush=True)
        self.assertFalse(failures, failures)


@skipUnless(FIXTURES, '设置 ERP_PROJECT_FIXTURES 后验收真实项目抽样写入流程')
class ProjectSampleImportTests(TransactionTestCase):
    """Run a real source row through upload, confirmation and the MySQL worker."""
    setUp = fixtures.InitializationImportTests.setUp

    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage as storage
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()
    def file(self, duplicate=False):
        source = load_workbook(next(Path(FIXTURES).glob('*.xlsx')), read_only=True, data_only=True)
        try:
            rows = source.active.iter_rows(values_only=True)
            header = list(next(rows))
            columns = [i for i, label in enumerate(header) if label not in ('库序号','序号','行号')]
            book = Workbook()
            sheet = book.active
            sheet.append([header[i] for i in columns])
            # One actual row keeps repeat-import and transaction assertions valid.
            row = next(rows)
            sheet.append([row[i] for i in columns])
            if duplicate:
                sheet.cell(1, len(columns)+1, '库序号')
                sheet.cell(2, len(columns)+1, 'DUPLICATE')
                sheet.append([row[i] for i in columns] + ['DUPLICATE'])
            content = BytesIO()
            book.save(content)
            return SimpleUploadedFile('project-sample.xlsx', content.getvalue())
        finally:
            source.close()

    def test_real_initialization_sample_reaches_weld_library(self):
        from platform_core import jobs
        from platform_core.job_worker import run_one
        from .services import Repository
        item = initialization.upload(self.ctx, [self.file()])['results'][0]
        sequence = item['preview']['rows'][0]['库序号']
        self.assertTrue(sequence)
        self.assertEqual(initialization.confirm(self.ctx, {'artifactId':item['artifactId']})['rowCount'], 1)
        source = Repository(self.project, self.user, 'InitializationWeldRow').rows()[0]
        self.assertEqual(source['values']['library_seq'], sequence)
        job = jobs.enqueue(self.ctx, 'pipecloud.initialize', {
            'initializationFilters': {name:False for name in ('prefabWeldArea','prefabMaterialType','autoJointType','autoWallThickness','autoDiameter','autoSegmentNo')},
        })
        self.assertTrue(run_one())
        job.refresh_from_db()
        self.assertEqual(job.status, 'succeeded', job.error)
        library = Repository(self.project, self.user, 'WeldLibraryRow').rows()
        self.assertEqual(len(library), 1)
        self.assertEqual(library[0]['values']['library_seq'], sequence)

    def test_actual_idf_upload_worker_publication_and_geometry(self):
        from platform_core.job_worker import run_one
        from platform_core.models import Job
        from .services import Repository
        self.client.force_login(self.user)
        path = sorted(Path(FIXTURES).rglob('*.idf'))[0]
        response = self.client.post(f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}', {
            'files':SimpleUploadedFile(path.name, path.read_bytes()),
            'units':json.dumps([path.parent.name]),
        })
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        publish_url = f'/api/pipecloud/pipecloud/models/publish/?project_id={self.project.pk}'
        published = self.client.post(publish_url, {'job_id':job.pk}, content_type='application/json')
        self.assertEqual(published.status_code, 200, published.content)
        components = Repository(self.project, self.user, 'IdfComponent').table.rows.count()
        self.assertGreater(components, 0)
        repeated = self.client.post(publish_url, {'job_id':job.pk}, content_type='application/json')
        self.assertEqual(repeated.json(), published.json())
        self.assertEqual(Repository(self.project, self.user, 'IdfComponent').table.rows.count(), components)
        geometry = self.client.get('/api/pipecloud/pipecloud/business/spools/', {
            'project_id':self.project.pk, 'includeModel':'true', 'page_size':1,
        })
        self.assertEqual(geometry.status_code, 200, geometry.content)
        self.assertTrue(geometry.json()['spools'])
        self.assertFalse(Repository(self.project, self.user, 'InitializationWeldRow').table.rows.exists())

    def test_actual_arrival_import_duplicate_rejection_and_withdrawal(self):
        from decimal import Decimal
        from django.core.exceptions import ValidationError
        from .services import Repository
        path = sorted(Path(FIXTURES).rglob('arrival/*.xlsx'))[0]
        raw = path.read_bytes()
        result = arrivals.upload(self.ctx, [SimpleUploadedFile(path.name, raw)])
        receipt_id = result['file']['receiptId']
        pipe = Repository(self.project, self.user, 'PipeMaterialRow')
        fitting = Repository(self.project, self.user, 'FittingMaterialRow')
        stock = pipe.rows() + fitting.rows()
        self.assertTrue(stock)
        self.assertTrue(any(Decimal(row['values']['stock_qty']) > 0 for row in stock))
        with self.assertRaises(ValidationError):
            arrivals.upload(self.ctx, [SimpleUploadedFile('renamed.xlsx', raw)])
        arrivals.withdraw(self.ctx, receipt_id)
        self.assertTrue(all(Decimal(row['values']['stock_qty']) == 0 for row in pipe.rows()+fitting.rows()))
