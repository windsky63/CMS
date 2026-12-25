import os
from pathlib import Path
import subprocess
from threading import Event, Thread
from unittest import skipUnless

from django.db import close_old_connections
from django.test import LiveServerTestCase, override_settings

from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage
from platform_core.job_worker import run_one
from platform_core.models import StoredFile
from . import test_sources as fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行排序与来源文件浏览器验收')
class ParserSourceBrowserTests(LiveServerTestCase):
    setUp = fixtures.ParserSourceTests.setUp

    def tearDown(self):
        for table in BusinessTable.objects.all():
            business_table_storage.drop_table(table)
        self.override.disable()
        self.directory.cleanup()
        super().tearDown()

    def test_application_drag_order_and_existing_source_calculation(self):
        self.client.force_login(self.admin)
        from platform_core import file_folders, files
        from platform_core.context import Context
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .tests import PCF as SOURCE
        source_ctx=Context(self.admin,self.source)
        folder=file_folders.save(source_ctx,{'name':'设计图纸'})
        child=file_folders.save(source_ctx,{'name':'装置 A','parent_id':folder['id']})
        file_folders.move_files(source_ctx,{'folder_id':folder['id'],'files':[{'id':self.file['id'],'location_revision':self.file['location_revision']}]})
        files.upload(source_ctx,SimpleUploadedFile('Child.pcf',SOURCE.encode()),folder_id=child['id'])
        files.upload(source_ctx,SimpleUploadedFile('说明.txt',b'notes'),folder_id=folder['id'])
        stop, errors = Event(), []

        def work():
            close_old_connections()
            try:
                while not stop.wait(.2):
                    run_one()
            except Exception as exc:
                errors.append(str(exc))
            finally:
                close_old_connections()

        worker = Thread(target=work, daemon=True)
        environment = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
                       'ERP_TEST_SESSION': self.client.session.session_key,
                       'ERP_TEST_TARGET': str(self.target.pk), 'ERP_TEST_TARGET_NAME': self.target.project_name, 'ERP_SOURCE_PLUGIN': 'pcf_idf', 'ERP_TEST_SOURCE_APPLICATION': str(self.source.pk)}
        script = Path(__file__).resolve().parents[3]/'frontend/tests/application-sources.browser.cjs'
        worker.start()
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[environment['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(script)], env=environment, capture_output=True,
                                        text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr + str(errors))
        finally:
            stop.set()
            worker.join(timeout=15)
        self.assertFalse(errors, errors)
        self.assertEqual(StoredFile.objects.filter(project=self.source).count(), 3)
