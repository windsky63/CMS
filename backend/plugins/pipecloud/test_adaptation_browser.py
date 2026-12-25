import os
import subprocess
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings
from openpyxl import Workbook
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.applications import create_application
from platform_core.job_worker import run_one
from .services import Repository


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行桌面浏览器验收')
class PipeCloudAdaptationBrowserTests(LiveServerTestCase):
    def test_desktop_isolation_header_upload_initialization_and_arrival_reversal(self):
        with TemporaryDirectory() as directory, override_settings(PRIVATE_MEDIA_ROOT=directory, CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user = get_user_model().objects.create_superuser('adaptation_browser', '', 'Test-password-938472')
            app = create_application(user, '桌面端项目', 'pipecloud')
            self.client.force_login(user)
            book = Workbook(); sheet = book.active
            sheet.append(['库序号', '单元号', '管线号', '焊接区域', '材质代号', '接头类型', '壁厚', '寸径',
                          'RT检测报告号', 'PT检测状态', '焊接方法', '现场备注'])
            sheet.append(['B-001', 'U1', 'P1', 'S', 'CS', 'BW', '10', '12', 'RT-001', '合格', 'GTAW', '保留备注'])
            path = Path(directory) / 'input.xlsx'; book.save(path)
            arrival = Workbook(); arrival_sheet = arrival.active
            arrival_sheet.append(['材料代码（NCC文本）', '发货数量（米/根）', '实际到货数量', '管子支数', '材料分类', '名称', '单位', '是否需防腐'])
            arrival_sheet.append(['P-001', '12', '12', '2', '直管', '管子', '米', '否'])
            arrival_path = Path(directory) / 'arrival.xlsx'; arrival.save(arrival_path)
            stopped = threading.Event(); failures = []
            def worker():
                close_old_connections()
                try:
                    while not stopped.wait(.3):
                        run_one()
                except BaseException as error:
                    failures.append(str(error))
                finally:
                    close_old_connections()
            thread = threading.Thread(target=worker, daemon=True); thread.start()
            try:
                env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                       'ERP_TEST_SESSION': self.client.session.session_key,
                       'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_UPLOAD': str(path), 'ERP_TEST_ARRIVAL': str(arrival_path)}
                script = Path(__file__).resolve().parents[3] / 'frontend/tests/pipecloud-adaptation.browser.cjs'
                result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr + str(failures))
                self.assertEqual(Repository(app, user, 'WeldLibraryRow').table.rows.count(), 1)
                self.assertEqual(Repository(app, user, 'WeldRtInspection').rows()[0]['values']['report_no'], 'RT-001')
                from decimal import Decimal
                stocks = Repository(app, user, 'PipeMaterialRow').rows()
                self.assertEqual(len(stocks), 2)
                self.assertTrue(all(Decimal(row['values']['stock_qty']) == 0 for row in stocks))
                self.assertEqual(Repository(app, user, 'MaterialStockMovement').table.rows.count(), 4)
            finally:
                stopped.set(); thread.join(timeout=20)
                for table in BusinessTable.objects.all():
                    storage.drop_table(table)
