import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
from unittest import skipUnless

from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings

from platform_core.job_worker import run_one
from . import test_workflow as fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行浏览器验收')
class PrefabBrowserTests(LiveServerTestCase):
    setUp = fixtures.CalculationWorkflowTests.setUp

    def tearDown(self):
        self.settings_override.disable()
        self.directory.cleanup()
        super().tearDown()

    def test_calculation_and_shared_parsing_workspaces(self):
        from platform_core.applications import create_application
        from platform_core.models import PluginApplication
        from pipecloud.models import Project
        parser_app = Project.objects.create(project_name='pcf_idf')
        PluginApplication.objects.create(plugin_id='pcf_idf', project=parser_app)
        stopped, errors = Event(), []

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
            source = Path(directory)/'L.pcf'
            source.write_text(fixtures.SOURCE, encoding='utf-8')
            environment = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                           'ERP_TEST_SESSION': self.client.session.session_key,
                           'ERP_TEST_PROJECT': str(self.project.pk), 'ERP_PARSER_PROJECT': str(parser_app.pk), 'ERP_TEST_SOURCE': str(source)}
            script = Path(__file__).resolve().parents[3]/'frontend/tests/prefab-depth.browser.cjs'
            worker.start()
            try:
                with override_settings(CSRF_TRUSTED_ORIGINS=[environment['ERP_BROWSER_URL']]):
                    result = subprocess.run(['node', str(script)], env=environment, capture_output=True,
                                            text=True, encoding='utf-8', timeout=150)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr + str(errors))
            finally:
                stopped.set()
                worker.join(timeout=15)
        self.assertFalse(errors, errors)
