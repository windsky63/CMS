import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置ERP_BROWSER_URL后运行流程画布验收')
class CompositeCanvasBrowserTests(LiveServerTestCase):
    def test_publish_and_execute_join_then_subprocess(self):
        user=get_user_model().objects.create_superuser('canvas_owner','','Test-password-884412')
        project=Project.objects.create(project_name='并行审批验收')
        table=forms.save_definition(project,{'name':'审批单','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]})
        from platform_core.applications import ensure_applications
        ensure_applications()
        self.client.force_login(user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_PROJECT':str(project.pk),'ERP_TEST_TABLE':str(table.pk),'ERP_TEST_SESSION':self.client.session.session_key}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                script=Path(__file__).resolve().parents[3]/'frontend/tests/composite-flow.browser.cjs'
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        finally:
            for item in BusinessTable.objects.all(): storage.drop_table(item)
