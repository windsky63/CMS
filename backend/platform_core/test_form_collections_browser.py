import os
from pathlib import Path
import subprocess
from unittest import skipUnless
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import BusinessTable,BusinessTableRow
from pipecloud.services import business_table_storage
from . import test_form_collections as fixtures
from .models import FormCollectionLink,FormCollectionSubmission


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'需要 ERP_BROWSER_URL')
class FormCollectionBrowserTests(LiveServerTestCase):
    setUp=fixtures.FormCollectionTests.setUp
    def tearDown(self):
        for table in BusinessTable.objects.all():business_table_storage.drop_table(table)
        super().tearDown()

    def test_feature_navigation_and_anonymous_submission(self):
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_PROJECT':str(self.project.pk),'ERP_TEST_TABLE':str(self.table.pk)}
        script=Path(__file__).resolve().parents[2]/'frontend/tests/form-collections.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=150)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(BusinessTableRow.objects.get(table=self.table).values['code'],'GUEST-001')
        self.assertEqual(FormCollectionSubmission.objects.count(),1)
        self.assertFalse(FormCollectionLink.objects.get().enabled)
