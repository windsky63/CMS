from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TransactionTestCase, override_settings
from pipecloud.models import AccessRole, BusinessTable, Project, UserProjectRole, WorkflowDefinition
from pipecloud.services import business_tables as forms, business_table_storage as physical
from .context import Context
from . import files
from .models import ApplicationPlugin, Job


class ApplicationDeletionTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.settings = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.settings.enable()
        self.admin = get_user_model().objects.create_superuser('delete_admin', '', 'Test-password-39481')
        self.project = Project.objects.create(project_name='Delete application')
        self.other = Project.objects.create(project_name='Keep application')
        self.client.force_login(self.admin)

    def tearDown(self):
        for table in BusinessTable.objects.all(): physical.drop_table(table)
        self.settings.disable()
        self.directory.cleanup()
        super().tearDown()

    def table(self):
        return forms.save_definition(self.project, {'name': 'Data', 'fields': [
            {'key': 'code', 'label': 'Code', 'type': 'text', 'required': True, 'unique': True}]})

    def preview(self):
        response = self.client.get(f'/api/pipecloud/projects/{self.project.pk}/deletion/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def delete(self, preview, name=None):
        return self.client.delete(f'/api/pipecloud/projects/{self.project.pk}/',
            {'confirmation': preview['confirmation'], 'name': name or self.project.project_name}, content_type='application/json')

    def test_confirmed_delete_removes_protected_resources_files_and_physical_tables(self):
        table = self.table()
        forms.save_row(self.project, table.pk, {'schemaRevision': 1, 'values': {'code': 'A'}})
        WorkflowDefinition.objects.create(table=table, name='Workflow', nodes=[])
        ApplicationPlugin.objects.create(project=self.project, plugin_id='pipecloud')
        files.upload(Context(self.admin, self.project), SimpleUploadedFile('a.txt', b'content'), table_id=table.pk)
        name = physical.table_model(table)._meta.db_table
        preview = self.preview()
        self.assertEqual(preview['impact']['tables'], 1)
        self.assertEqual(preview['impact']['records'], 1)
        self.assertEqual(preview['impact']['files'], 1)
        self.assertFalse(preview['blockers'])
        response = self.delete(preview)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        self.assertTrue(Project.objects.filter(pk=self.other.pk).exists())
        self.assertNotIn(name, connection.introspection.table_names())
        from pathlib import Path
        self.assertFalse(any(p.is_file() for p in Path(self.directory.name).rglob('*')))

    def test_confirmation_is_bound_to_actor_name_and_current_data(self):
        table = self.table()
        preview = self.preview()
        self.assertEqual(self.delete(preview, 'wrong name').status_code, 400)
        forms.save_row(self.project, table.pk, {'schemaRevision': 1, 'values': {'code': 'changed'}})
        self.assertEqual(self.delete(preview).status_code, 400)
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())

    def test_delete_permission_and_entire_application_scope_are_required(self):
        role = AccessRole.objects.create(name='Editor', permissions=['project.view', 'project.edit'])
        user = get_user_model().objects.create_user('delete_member')
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        self.client.force_login(user)
        self.assertEqual(self.client.get(f'/api/pipecloud/projects/{self.project.pk}/deletion/').status_code, 403)
        role.permissions.append('project.delete'); role.save()
        preview = self.preview()
        self.assertEqual(self.delete(preview).status_code, 200)

    def test_external_references_and_running_jobs_block_deletion(self):
        table = self.table()
        BusinessTable.objects.create(project=self.other, name='External', fields=[{'key': 'ref', 'label': 'Reference', 'type': 'text', 'unique': False, 'reference': {'table': f'custom:{table.pk}', 'field': 'code'}}])
        preview = self.preview()
        self.assertTrue(preview['blockers'])
        self.assertEqual(self.delete(preview).status_code, 400)
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())

    def test_running_job_is_not_removed(self):
        from django.utils import timezone
        Job.objects.create(project=self.project, actor=self.admin, kind='test', status='running', run_after=timezone.now())
        preview = self.preview()
        self.assertTrue(preview['blockers'])
        self.assertEqual(self.delete(preview).status_code, 400)

    def test_old_deleted_form_audits_are_removed_with_the_application(self):
        from .models import FormConfigurationAudit
        FormConfigurationAudit.objects.create(project_id_value=self.project.pk, table_id_value=999999,
            actor=self.admin, kind='behavior', previous={}, current={'rules': ['historical']})
        preview = self.preview()
        self.assertEqual(preview['impact']['histories'], 1)
        response = self.delete(preview)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(FormConfigurationAudit.objects.filter(project_id_value=self.project.pk).exists())

    def test_physical_cleanup_failure_keeps_retryable_journal(self):
        from .models import ApplicationDeletion
        from .application_deletion import cleanup
        item = files.upload(Context(self.admin, self.project), SimpleUploadedFile('retry.txt', b'content'))
        with patch('django.core.files.storage.FileSystemStorage.delete', side_effect=OSError('unavailable')):
            response = self.delete(self.preview())
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['cleanup_pending'])
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        deletion = ApplicationDeletion.objects.get(project_id_value=self.project.pk)
        self.assertTrue(files.storage().exists(deletion.storage_keys[0]))
        cleanup(deletion)
        deletion.refresh_from_db()
        self.assertEqual(deletion.status, 'completed')
        self.assertFalse(files.storage().exists(deletion.storage_keys[0]))

    def test_pipecloud_application_can_be_deleted_with_all_its_bindings(self):
        from .application_features import enable_application_plugin
        from plugins.pipecloud.models import FormBinding
        enable_application_plugin(self.project, self.admin, 'pipecloud')
        table_ids = list(BusinessTable.objects.filter(project=self.project).values_list('pk', flat=True))
        self.assertTrue(FormBinding.objects.filter(workspace__project=self.project).exists())
        response = self.delete(self.preview())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(FormBinding.objects.exists())
        physical_names = set(connection.introspection.table_names())
        self.assertFalse({f'pipecloud_user_table_{pk}' for pk in table_ids} & physical_names)
