import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage
from . import test_design_protection as fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'需要 ERP_BROWSER_URL')
class ProtectedDesignBrowserTests(LiveServerTestCase):
    setUp=fixtures.DesignProtectionTests.setUp
    def tearDown(self):
        for table in BusinessTable.objects.all():business_table_storage.drop_table(table)
        super().tearDown()

    def test_locked_schema_allows_canvas_presentation_only(self):
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_PROJECT':str(self.project.pk),'ERP_TEST_TABLE':str(self.table.pk)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/protected-form-design.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=150)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
