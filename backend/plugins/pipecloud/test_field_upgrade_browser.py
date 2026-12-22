import os
from pathlib import Path
import subprocess
from threading import Event, Thread
from unittest import skipUnless

from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.job_worker import run_one
from platform_core.models import ApplicationPlugin, BooleanFieldUpgrade
from . import test_field_upgrade as fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行字段升级浏览器验收')
class FieldUpgradeBrowserTests(LiveServerTestCase):
    setUp = fixtures.PipeCloudFieldUpgradeTests.setUp
    old_row = fixtures.PipeCloudFieldUpgradeTests.old_row

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_backup_and_in_place_upgrade_through_application_feature_panel(self):
        row = self.old_row('False')
        stopped = Event()
        errors = []

        def work():
            close_old_connections()
            try:
                while not stopped.wait(.2):
                    run_one()
            except Exception as exc:
                errors.append(str(exc))
            finally:
                close_old_connections()

        worker = Thread(target=work, daemon=True)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key, 'ERP_TEST_PROJECT': str(self.project.pk),
               'ERP_TEST_TABLE': str(self.table.pk)}
        script = Path(__file__).resolve().parents[3] / 'frontend/tests/pipecloud-field-upgrade.browser.cjs'
        worker.start()
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            stopped.set()
            worker.join(timeout=10)
        self.assertFalse(errors, errors)
        row.refresh_from_db()
        self.table.refresh_from_db()
        self.assertIs(row.values['completed_flag'], False)
        self.assertEqual(next(field for field in self.table.fields if field['key'] == 'completed_flag')['type'], 'boolean')
        self.assertEqual(BooleanFieldUpgrade.objects.get(table=self.table).status, 'completed')
        self.assertEqual(ApplicationPlugin.objects.get(project=self.project, plugin_id='pipecloud').initialized_version, 3)
