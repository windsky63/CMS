import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project
from .models import FileUploadSession,StoredFile


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行浏览器验收')
class PlatformReliabilityBrowserTests(LiveServerTestCase):
    def test_english_session_failure_and_resumable_upload(self):
        user=get_user_model().objects.create_superuser('phase2-browser')
        project=Project.objects.create(project_name='Business data stays 中文')
        self.client.force_login(user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(project.pk)}
        with TemporaryDirectory() as folder,override_settings(PRIVATE_MEDIA_ROOT=folder,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            result=subprocess.run(['node',str(Path(__file__).resolve().parents[2]/'frontend/tests/platform-reliability.browser.cjs')],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(FileUploadSession.objects.filter(project=project,status='completed').count(),1)
            file=StoredFile.objects.get(project=project,name='业务数据.txt')
            self.assertEqual(file.versions.get().size,9*1024*1024)
