import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import skipUnless

from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings
from django.utils import timezone

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from platform_core.job_worker import run_one
from . import test_plan_execution as fixtures
from .test_parsing import IDF
from .services import Repository


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行业务浏览器验收')
class BusinessBrowserTests(LiveServerTestCase):
    setUp = fixtures.PlanExecutionTests.setUp
    file = fixtures.PlanExecutionTests.file
    upload = fixtures.PlanExecutionTests.upload
    seed = fixtures.PlanExecutionTests.seed
    submit = fixtures.PlanExecutionTests.submit
    job = fixtures.PlanExecutionTests.job
    prepare = fixtures.PlanExecutionTests.prepare
    post = fixtures.PlanExecutionTests.post

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_today_completion_design_confirmation_model_and_export(self):
        self.prepare()
        stopped = Event(); errors = []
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
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'LINE-100.idf'; path.write_bytes(IDF)
            env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                   'ERP_TEST_SESSION': self.client.session.session_key, 'ERP_TEST_PROJECT': str(self.project.pk),
                   'ERP_TEST_IDF': str(path)}
            script = Path(__file__).resolve().parents[3] / 'frontend/tests/pipecloud-business.browser.cjs'
            worker.start()
            try:
                with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
                    result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=420)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr + str(errors))
            finally:
                stopped.set(); worker.join(timeout=15)
        self.assertFalse(errors, errors)
        self.assertIs(Repository(self.project, self.user, 'WeldLibraryRow').rows()[0]['values']['material_cutting_status'], True)
        self.assertEqual(len(Repository(self.project, self.user, 'IdfModelVersion').rows()), 1)
