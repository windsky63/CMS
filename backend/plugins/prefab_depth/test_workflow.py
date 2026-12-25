from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings

from pipecloud.models import Project, AccessRole, UserProjectRole
from platform_core import jobs
from platform_core.applications import create_application
from platform_core.models import Job, StoredFile
from .tests.test_source_input import HEADER, part

SOURCE = HEADER + part('PIPE', 1000, 2000, 'P') + part('FLANGE', 2000, 2100, 'F') + part('WELD', 2000, 2000, 'W')


class CalculationWorkflowTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.settings_override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.settings_override.enable()
        self.user = get_user_model().objects.create_superuser('depth-admin', password='test')
        from platform_core.models import PluginApplication
        from pipecloud.models import Project
        self.project = Project.objects.create(project_name='prefab_depth')
        PluginApplication.objects.create(plugin_id='prefab_depth', project=self.project)
        self.other = Project.objects.create(project_name='其他应用')
        self.client.force_login(self.user)

    def tearDown(self):
        self.settings_override.disable()
        self.directory.cleanup()
        super().tearDown()

    def url(self, path='uploads/'):
        return f'/api/pipecloud/prefab_depth/{path}?project_id={self.project.pk}'

    def test_calculate_outputs_audited_workbook_without_pipecloud_writes(self):
        response = self.client.post(self.url(), {'files': SimpleUploadedFile('L.pcf', SOURCE.encode()), 'units': '["U"]'})
        self.assertEqual(response.status_code, 200, response.content)
        item = jobs.claim()
        jobs.execute(item.pk, item.lease_token)
        item.refresh_from_db()
        self.assertEqual(item.status, 'succeeded', item.error)
        response = self.client.get(self.url(f'jobs/{item.pk}/result/'))
        self.assertEqual(response.status_code, 200, response.content)
        result = response.json()
        self.assertEqual(result['summary']['rows'], 1)
        self.assertEqual(result['summary']['human_review'], 'pending')
        self.assertEqual(result['rows'][0]['单元号'], 'U')
        self.assertIn('result-运行后.xlsx', [row['name'] for row in result['files']])
        self.assertIn('audit.zip', [row['name'] for row in result['files']])
        response = self.client.get(f'/api/pipecloud/prefab_depth/jobs/{item.pk}/result/', {'project_id': self.other.pk})
        self.assertIn(response.status_code, (403, 404))

    def test_no_run_permission_and_invalid_options_do_not_store_files(self):
        response = self.client.post(self.url(), {'files': SimpleUploadedFile('L.pcf', SOURCE.encode()),
                                               'options': '{"stock_cs_m":1000}'})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StoredFile.objects.exists())
        user = get_user_model().objects.create_user('reader')
        role = AccessRole.objects.create(name='预制只读', permissions=['project.view', 'prefab_depth.view'])
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        self.client.force_login(user)
        response = self.client.post(self.url(), {'files': SimpleUploadedFile('L.pcf', SOURCE.encode())})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Job.objects.exists())
