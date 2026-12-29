import json
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings

from pipecloud.models import Project, AccessRole, UserProjectRole
from platform_core import files, jobs
from platform_core.applications import create_application
from platform_core.context import Context
from platform_core.models import StoredFile
from .tests import PCF as SOURCE


class ParserSourceTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.override.enable()
        self.admin = get_user_model().objects.create_superuser('source-admin', password='test')
        self.user = get_user_model().objects.create_user('source-reader')
        from platform_core.models import PluginApplication
        from pipecloud.models import Project
        self.target = Project.objects.create(project_name='pcf_idf')
        PluginApplication.objects.create(plugin_id='pcf_idf', project=self.target)
        self.source = Project.objects.create(project_name='工程项目资料')
        self.other = Project.objects.create(project_name='不可访问的项目')
        target_role = AccessRole.objects.create(name='计算', permissions=['project.view', 'project.edit', 'pcf_idf.view', 'pcf_idf.run'])
        self.source_role = AccessRole.objects.create(name='资料只读', permissions=['project.view'])
        UserProjectRole.objects.create(user=self.user, project=self.target, role=target_role)
        UserProjectRole.objects.create(user=self.user, project=self.source, role=self.source_role)
        self.file = files.upload(Context(self.admin, self.source), SimpleUploadedFile('L.pcf', SOURCE.encode()))
        self.client.force_login(self.user)

    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage
        for table in BusinessTable.objects.all():
            business_table_storage.drop_table(table)
        self.override.disable()
        self.directory.cleanup()
        super().tearDown()

    def submit(self, source=None):
        return self.client.post(f'/api/pipecloud/pcf_idf/runs/?project_id={self.target.pk}', {
            'source_project_id': (source or self.source).pk,
            'files': json.dumps([{'id': self.file['id'], 'revision': self.file['revision'], 'unit': 'U'}]),
            'options': '{}',
        })

    def test_readable_source_files_can_be_calculated_without_uploading_again(self):
        response = self.client.get('/api/pipecloud/pcf_idf/sources/files/',
                                   {'project_id': self.target.pk, 'source_project_id': self.source.pk})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([item['id'] for item in response.json()['files']], [self.file['id']])
        response = self.submit()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(StoredFile.objects.count(), 1)
        item = jobs.claim()
        jobs.execute(item.pk, item.lease_token)
        item.refresh_from_db()
        self.assertEqual(item.status, 'succeeded', item.error)
        self.assertEqual(StoredFile.objects.filter(project=self.source).count(), 1)
        self.assertTrue(StoredFile.objects.filter(project=self.target).exists())
        self.assertEqual(item.result['summary']['source_project_name'], self.source.project_name)

    def test_missing_result_content_returns_actionable_error_instead_of_500(self):
        response = self.submit()
        self.assertEqual(response.status_code, 200, response.content)
        item = jobs.claim()
        jobs.execute(item.pk, item.lease_token)
        item.refresh_from_db()
        self.assertEqual(item.status, 'succeeded', item.error)
        reference = next(row for row in item.result['files'] if row['name'] == 'result.json')
        version = StoredFile.objects.get(pk=reference['id']).versions.get(number=reference['revision'])
        files.storage().delete(version.storage_key)

        response = self.client.get(f'/api/pipecloud/pcf_idf/jobs/{item.pk}/result/',
                                   {'project_id': self.target.pk})

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('结果文件缺失', response.json()['error'])
        self.assertIn('重新解析', response.json()['error'])

    def test_other_application_and_revoked_read_permission_are_rejected(self):
        denied = self.client.get('/api/pipecloud/pcf_idf/sources/files/',
                                {'project_id': self.target.pk, 'source_project_id': self.other.pk})
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(self.submit(self.other).status_code, 403)
        self.assertEqual(self.submit().status_code, 200)
        self.source_role.permissions = []
        self.source_role.save()
        item = jobs.claim()
        jobs.execute(item.pk, item.lease_token)
        item.refresh_from_db()
        self.assertEqual(item.status, 'failed')
        self.assertFalse(StoredFile.objects.filter(project=self.target).exists())

    def test_source_revision_is_checked_before_enqueue(self):
        files.upload(Context(self.admin, self.source), SimpleUploadedFile('L.pcf', SOURCE.encode()), self.file['id'], self.file['revision'])
        self.assertEqual(self.submit().status_code, 400)

    def test_folder_source_selection_uses_read_only_source_permissions(self):
        from platform_core.file_folders import save
        folder=save(Context(self.admin,self.source),{'name':'工程图纸'})
        stored=files.upload(Context(self.admin,self.source),SimpleUploadedFile('folder.pcf',SOURCE.encode()),folder_id=folder['id'])
        url='/api/pipecloud/pcf_idf/sources/files/'
        params={'project_id':self.target.pk,'source_project_id':self.source.pk,'folder_id':'root'}
        result=self.client.get(url,params)
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()['folders'][0]['id'],folder['id'])
        result=self.client.get(url,{**params,'folder_id':folder['id'],'recursive':'true','cursor':'start'})
        self.assertEqual([row['id'] for row in result.json()['files']],[stored['id']])

    def test_form_files_follow_source_form_read_permission(self):
        from pipecloud.services import business_tables
        table = business_tables.save_definition(self.source, {'name': '设计资料表', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
        ]})
        stored = files.upload(Context(self.admin, self.source), SimpleUploadedFile('private.pcf', SOURCE.encode()), table_id=table.pk)
        url = '/api/pipecloud/pcf_idf/sources/files/'
        params = {'project_id': self.target.pk, 'source_project_id': self.source.pk}
        self.assertNotIn(stored['id'], [item['id'] for item in self.client.get(url, params).json()['files']])
        self.file = stored
        self.assertEqual(self.submit().status_code, 403)
        self.source_role.permissions.append('form.view')
        self.source_role.save()
        self.assertIn(stored['id'], [item['id'] for item in self.client.get(url, params).json()['files']])

    def test_lazy_folder_rules_empty_skip_and_fixed_job_manifest(self):
        from platform_core import file_folders
        from platform_core.models import Job
        folder=file_folders.save(Context(self.admin,self.source),{'name':'Empty'})
        selection={'folders':[{'folder_id':folder['id'],'revision':folder['revision'],'table_id':None,'unit':'U'}]}
        body={'source_project_id':self.source.pk,'files':'[]','options':'{}','selection':json.dumps(selection)}
        url=f'/api/pipecloud/pcf_idf/runs/?project_id={self.target.pk}'
        response=self.client.post(url,body)
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json(),{'job':None,'skipped':True})
        self.assertEqual(Job.objects.count(),0)
        stored=files.upload(Context(self.admin,self.source),SimpleUploadedFile('chosen.pcf',SOURCE.encode()),folder_id=folder['id'])
        preview=self.client.post(f'/api/pipecloud/pcf_idf/sources/selection/?project_id={self.target.pk}',{'source_project_id':self.source.pk,'files':[],'selection':selection},content_type='application/json')
        self.assertEqual(preview.status_code,200,preview.content)
        self.assertEqual([row['id'] for row in preview.json()['files']],[stored['id']])
        response=self.client.post(url,body)
        self.assertEqual(response.status_code,200,response.content)
        item=Job.objects.get()
        files.upload(Context(self.admin,self.source),SimpleUploadedFile('later.pcf',SOURCE.encode()),folder_id=folder['id'])
        self.assertEqual([row['id'] for row in item.payload['files']],[stored['id']])
