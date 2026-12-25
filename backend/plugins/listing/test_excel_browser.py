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
from pipecloud.models import Project, BusinessTable, ApplicationMenu
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.application_features import enable_application_plugin
from platform_core.job_worker import run_one
from platform_core.role_access import default_role


@skipUnless(os.environ.get('ERP_BROWSER_URL'), 'Set ERP_BROWSER_URL for browser integration')
class ExcelFormBrowserTests(LiveServerTestCase):
    def test_excel_generation_tooltips_and_checkbox_only_tree_selection(self):
        admin = get_user_model().objects.create_superuser('excel_browser_admin', '', 'Browser-test-password-1029')
        app = Project.objects.create(project_name='Excel浏览器应用')
        table = forms.save_definition(app, {'name': '既有表单', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True}]})
        ApplicationMenu.objects.create(project=app, nodes=[{'id': 'manual', 'kind': 'group', 'name': '人工表单', 'children': [
            {'id': 'existing', 'kind': 'form', 'name': table.name, 'table_id': table.pk}]},
            {'id': 'excel-board', 'kind': 'dashboard', 'name': '验收看板'}])
        stop = threading.Event(); failures = []
        def worker():
            try:
                while not stop.is_set():
                    run_one(); stop.wait(.1)
            except Exception as exc: failures.append(str(exc))
            finally: close_old_connections()
        thread = None
        try:
            from platform_core.preset_roles import ensure
            ensure()
            enable_application_plugin(app, admin, 'pipecloud'); default_role()
            self.client.force_login(admin)
            with TemporaryDirectory() as directory:
                book = Workbook(); sheet = book.active; sheet.title = '材料'
                sheet.append(['编号', '数量', '完工']); sheet.append(['001', 2, True]); sheet.append(['002', 3, False])
                source = Path(directory) / '材料导入.xlsx'; book.save(source)
                env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url, 'ERP_TEST_SESSION': self.client.session.session_key,
                    'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(table.pk), 'ERP_EXCEL_FILE': str(source)}
                thread = threading.Thread(target=worker, daemon=True); thread.start()
                script = Path(__file__).resolve().parents[3] / 'frontend/tests/excel-form.browser.cjs'
                with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                    result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=180)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr + repr(failures))
            self.assertFalse(failures, failures)
            imported = BusinessTable.objects.get(project=app, name='Excel自动生成表单')
            self.assertEqual(imported.rows.count(), 2)
            self.assertEqual(imported.fields[2]['type'], 'number')
            self.assertEqual(imported.rows.order_by('pk').first().values['column_1'], '001')
            self.assertFalse(BusinessTable.objects.get(project=app, name='仅生成结构').rows.exists())
        finally:
            stop.set()
            if thread: thread.join(timeout=15)
            for item in BusinessTable.objects.all(): storage.drop_table(item)
