import os
from pathlib import Path
import subprocess
from unittest import skipUnless

from django.test import LiveServerTestCase, override_settings
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage
from .models import APIAudit, APIKey
from .tests import fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行开放接口浏览器验收')
class OpenAPIBrowserTests(LiveServerTestCase):
    def setUp(self):
        fixtures(self)

    def tearDown(self):
        for table in BusinessTable.objects.all():
            business_table_storage.drop_table(table)
        super().tearDown()

    def test_admin_issues_both_key_types_and_external_http_call_works(self):
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                   'ERP_TEST_SESSION': self.manager.session.session_key}
            script = Path(__file__).resolve().parents[3] / 'frontend/tests/open-api.browser.cjs'
            result = subprocess.run(['node', str(script)], env=env, capture_output=True,
                                    text=True, encoding='utf-8', timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(APIKey.objects.filter(kind='permanent', status='revoked').exists())
        self.assertTrue(APIKey.objects.filter(kind='temporary', expires_at__isnull=False).exists())
        self.assertTrue(APIAudit.objects.filter(event='external_query', status_code=200).exists())

