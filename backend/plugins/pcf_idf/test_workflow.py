import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings

from pipecloud.models import Project
from platform_core import files, jobs
from platform_core.context import Context
from platform_core.models import Job
from .tests import PCF


class WorkflowTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.settings_override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.settings_override.enable()
        self.user = get_user_model().objects.create_superuser('parser-admin', password='test')
        self.project = Project.objects.create(project_name='解析应用')
        self.other = Project.objects.create(project_name='其他应用')
        self.ctx = Context(self.user, self.project)
        self.client.force_login(self.user)

    def tearDown(self):
        self.settings_override.disable()
        self.directory.cleanup()
        super().tearDown()

    def test_parse_upload_execute_preview_and_foreign_result(self):
        response = self.client.post(f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}',
                                    {'files': SimpleUploadedFile('LINE-100.pcf', PCF.encode())})
        self.assertEqual(response.status_code, 200, response.content)
        item = jobs.claim()
        jobs.execute(item.pk, item.lease_token)
        item.refresh_from_db()
        self.assertEqual(item.status, 'succeeded', item.error)
        response = self.client.get(f'/api/pipecloud/pcf_idf/jobs/{item.pk}/result/', {'project_id': self.project.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()['rows'])
        foreign = self.client.get(f'/api/pipecloud/pcf_idf/jobs/{item.pk}/result/', {'project_id': self.other.pk})
        self.assertEqual(foreign.status_code, 404)

    def test_input_revision_and_project_are_revalidated(self):
        from .workflow import authorize_inputs
        stored = files.upload(self.ctx, SimpleUploadedFile('line.pcf', PCF.encode()))
        payload = {'files': [{'id': stored['id'], 'revision': stored['revision'], 'unit': 'U'}], 'options': {}}
        authorize_inputs(self.ctx, payload)
        with self.assertRaises((PermissionDenied, ValidationError)):
            authorize_inputs(Context(self.user, self.other), payload)
        files.upload(self.ctx, SimpleUploadedFile('changed.pcf', PCF.encode()), stored['id'], stored['revision'])
        with self.assertRaises(ValidationError):
            authorize_inputs(self.ctx, payload)

    def test_more_than_100_files_can_be_uploaded_and_authorized(self):
        response = self.client.post(f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}', {
            'files': [SimpleUploadedFile(f'line-{index}.pcf', b'PCF') for index in range(101)],
        })
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(Job.objects.get().payload['files']), 101)
        from .workflow import authorize_inputs
        from platform_core.models import FileVersion
        # File-center files may exceed the local-upload limit and have no batch cap.
        FileVersion.objects.update(size=2 * 1024**3)
        authorize_inputs(self.ctx, Job.objects.get().payload)

    @override_settings(ERP_MAX_FILE_SIZE=4)
    def test_local_upload_limit_applies_to_each_file_not_the_batch(self):
        url = f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}'
        response = self.client.post(url, {'files': [
            SimpleUploadedFile('one.pcf', b'1234'), SimpleUploadedFile('two.idf', b'1234'),
        ]})
        self.assertEqual(response.status_code, 200, response.content)
        response = self.client.post(url, {'files': [
            SimpleUploadedFile('small.pcf', b'1234'), SimpleUploadedFile('large.pcf', b'12345'),
        ]})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(Job.objects.count(), 1)

    def test_cancelled_subprocess_is_terminated(self):
        from .workflow import run_isolated
        with TemporaryDirectory() as directory, patch('plugins.pcf_idf.workflow.subprocess.Popen') as spawn:
            process = spawn.return_value
            process.poll.return_value = None
            process.wait.return_value = 0
            job = type('CancelledJob', (), {'checkpoint': lambda *args: (_ for _ in ()).throw(jobs.Cancelled())})()
            with self.assertRaises(jobs.Cancelled):
                run_isolated(job, 'plugins.pcf_idf.runner', Path(directory), {})
            process.terminate.assert_called_once()

    def test_invalid_params_empty_mixed_paths_and_duplicate_names(self):
        url = f'/api/pipecloud/pcf_idf/uploads/?project_id={self.project.pk}'
        response = self.client.post(url, {'files': SimpleUploadedFile('bad.exe', b'test')})
        self.assertEqual(response.status_code, 400)
        response = self.client.post(url, {'files': [SimpleUploadedFile('same.pcf', PCF.encode()),
                                                  SimpleUploadedFile('same.pcf', PCF.encode())]})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Job.objects.exists())
