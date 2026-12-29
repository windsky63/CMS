import hashlib
import os
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from pipecloud.models import Project, AccessRole, UserProjectRole, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .context import Context
from .form_access import set_share
from . import files
from .models import StoredFile, FileVersion, FileAudit


class PrivateFilesTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.settings = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.settings.enable()
        users = get_user_model()
        self.admin = users.objects.create_superuser('file_admin', '', 'Test-password-849372')
        self.viewer = users.objects.create_user('file_viewer')
        self.editor = users.objects.create_user('file_editor')
        self.outsider = users.objects.create_user('file_outsider')
        self.project = Project.objects.create(project_name='文件应用')
        self.other = Project.objects.create(project_name='消费应用')
        for user, codes in [(self.viewer, ['project.view', 'form.view']), (self.editor, ['project.view', 'project.edit', 'files.delete', 'form.view', 'form.record.edit', 'form.record.create'])]:
            role = AccessRole.objects.create(name=user.username, permissions=codes)
            for project in (self.project, self.other): UserProjectRole.objects.create(user=user, project=project, role=role)
        self.ctx = Context(self.editor, self.project)
        self.client.force_login(self.editor)

    def tearDown(self):
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        self.settings.disable(); self.directory.cleanup()
        super().tearDown()

    def upload(self, value=b'first version', **kwargs):
        return files.upload(self.ctx, SimpleUploadedFile('document.txt', value), **kwargs)

    def test_excessive_page_is_rejected_without_a_database_error(self):
        self.upload()
        response=self.client.get(f'/api/pipecloud/platform/files/?project_id={self.project.pk}&page={2**80}')
        self.assertEqual(response.status_code,400,response.content)

    def test_listed_file_actions_follow_each_files_actual_scope(self):
        table = self.table()
        bound = self.upload(table_id=table.pk)
        ordinary = self.upload()
        role = AccessRole.objects.get(name=self.editor.username)
        role.permissions = ['project.view', 'project.edit', 'files.delete', 'form.view']
        role.save(update_fields=['permissions'])
        response = self.client.get(f'/api/pipecloud/platform/files/?project_id={self.project.pk}')
        self.assertEqual(response.status_code, 200)
        actions = {item['id']: item['capabilities'] for item in response.json()['files']}
        response = self.client.get(f'/api/pipecloud/platform/files/?project_id={self.project.pk}&table_id={table.pk}')
        self.assertEqual(response.status_code, 200)
        actions.update({item['id']: item['capabilities'] for item in response.json()['files']})
        self.assertFalse(actions[bound['id']]['can_replace'])
        self.assertFalse(actions[bound['id']]['can_delete'])
        self.assertTrue(actions[ordinary['id']]['can_replace'])
        self.assertTrue(actions[ordinary['id']]['can_delete'])

    def table(self):
        return forms.save_definition(self.project, {'name': '附件表', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'attachment', 'label': '附件', 'type': 'text'}]})

    def url(self, suffix='', project=None):
        return f'/api/pipecloud/platform/files/{suffix}?project_id={(project or self.project).pk}'

    def test_real_http_upload_version_download_and_safe_metadata(self):
        response = self.client.post(self.url(), {'file': SimpleUploadedFile('report.txt', b'hello file')})
        self.assertEqual(response.status_code, 200, response.content)
        item = response.json()['file']
        response = self.client.get(self.url(f'{item["id"]}/content/'))
        self.assertEqual(b''.join(response.streaming_content), b'hello file')
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        self.assertIn('attachment;', response.headers['Content-Disposition'])
        response = self.client.post(self.url(f'{item["id"]}/'), {'revision': 1, 'file': SimpleUploadedFile('new.txt', b'new version')})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['file']['version'], 2)
        response = self.client.get(self.url(f'{item["id"]}/content/') + '&version=1')
        self.assertEqual(b''.join(response.streaming_content), b'hello file')
        detail = self.client.get(self.url(f'{item["id"]}/')).json()
        self.assertEqual(detail['versions'][0]['sha256'], hashlib.sha256(b'new version').hexdigest())
        self.assertNotIn('storage_key', str(detail))
        response = self.client.post(self.url(f'{item["id"]}/'), {'revision': 1, 'file': SimpleUploadedFile('stale.txt', b'stale')})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(FileVersion.objects.count(), 2)

    def test_application_isolation_and_existing_permissions(self):
        item = self.upload()
        self.client.force_login(self.viewer)
        response = self.client.get(self.url(f'{item["id"]}/content/'))
        self.assertEqual(response.status_code, 200); response.close()
        self.assertEqual(self.client.post(self.url(), {'file': SimpleUploadedFile('a.txt', b'data')}).status_code, 403)
        self.assertEqual(self.client.get(self.url(f'{item["id"]}/content/', self.other)).status_code, 403)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(self.url()).status_code, 403)
        self.assertEqual(self.client.get(self.url(f'{item["id"]}/content/')).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url(f'{item["id"]}/content/')).status_code, 401)

    def test_shared_form_exposes_only_linked_files_and_readonly_blocks_writes(self):
        table = self.table()
        row = forms.save_row(self.project, table.pk, {'schemaRevision': 1, 'values': {'code': 'A'}})
        item = self.upload()
        unrelated = self.upload(b'private')
        files.link(self.ctx, item['id'], row.pk, 'attachment')
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 0})
        consumer = Context(self.editor, self.other)
        version, stream = files.download(consumer, item['id'])
        with stream: self.assertEqual(stream.read(), b'first version')
        with self.assertRaises(PermissionDenied): files.get(consumer, unrelated['id'])
        with self.assertRaises(PermissionDenied): files.change_deleted(consumer, item['id'], 1)
        with self.assertRaises(PermissionDenied): files.link(consumer, item['id'], row.pk, 'attachment', remove=True)
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'none', 'revision': 1})
        with self.assertRaises(PermissionDenied): files.get(consumer, item['id'])

    def test_replacing_one_file_requires_write_on_all_referencing_forms(self):
        shared = self.table()
        second = forms.save_definition(self.project, {'name': '第二张表', 'fields': shared.fields})
        item = self.upload()
        for table in (shared, second):
            row = forms.save_row(self.project, table.pk, {'schemaRevision': 1, 'values': {'code': 'A'}})
            files.link(self.ctx, item['id'], row.pk, 'attachment')
        consumer = Context(self.editor, self.other)
        set_share(self.project, self.admin, shared.pk, {'project_id': self.other.pk, 'mode': 'write', 'revision': 0})
        for mode, revision in ((None, 0), ('read', 0), ('write', 1)):
            if mode:
                set_share(self.project, self.admin, second.pk, {'project_id': self.other.pk, 'mode': mode, 'revision': revision})
            if mode != 'write':
                with self.assertRaises(PermissionDenied):
                    files.upload(consumer, SimpleUploadedFile('v2.txt', b'changed'), item['id'], 1)
                version, stream = files.download(consumer, item['id'])
                with stream:
                    self.assertEqual(stream.read(), b'first version')
                self.assertEqual(FileVersion.objects.filter(file_id=item['id']).count(), 1)
        updated = files.upload(consumer, SimpleUploadedFile('v2.txt', b'changed'), item['id'], 1)
        self.assertEqual(updated['version'], 2)

    def test_table_upload_from_shared_writer_and_revocation(self):
        table = self.table()
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'write', 'revision': 0})
        consumer = Context(self.editor, self.other)
        item = files.upload(consumer, SimpleUploadedFile('shared.csv', b'a,b\n1,2'), table_id=table.pk)
        self.assertEqual(StoredFile.objects.get(pk=item['id']).project_id, self.project.pk)
        self.assertEqual(files.listing(consumer, table_id=table.pk)['total'], 1)
        self.assertEqual(files.listing(consumer)['total'], 0)
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 1})
        with self.assertRaises(PermissionDenied): files.upload(consumer, SimpleUploadedFile('shared.csv', b'v2'), item['id'], 1)

    def test_referenced_file_cannot_be_deleted_and_approved_record_cannot_relink(self):
        table = self.table()
        row = forms.save_row(self.project, table.pk, {'schemaRevision': 1, 'values': {'code': 'A'}})
        item = self.upload()
        files.link(self.ctx, item['id'], row.pk, 'attachment')
        with self.assertRaises(ValidationError): files.change_deleted(self.ctx, item['id'], 1)
        from pipecloud.models import WorkflowDefinition, WorkflowInstance
        definition = WorkflowDefinition.objects.create(table=table, name='审批', nodes=[])
        WorkflowInstance.objects.create(definition=definition, row=row, starter=self.admin, title='审批', nodes=[], definition_version=1, status='approved')
        with self.assertRaises(ValidationError): files.link(self.ctx, item['id'], row.pk, 'attachment', remove=True)
        with self.assertRaises(ValidationError): self.upload(b'replace approved attachment', file_id=item['id'], revision=1)

    def test_trash_restore_expiration_and_orphan_cleanup(self):
        item = self.upload()
        deleted = files.change_deleted(self.ctx, item['id'], 1)
        with self.assertRaises(ValidationError): files.get(self.ctx, item['id'])
        restored = files.change_deleted(self.ctx, item['id'], deleted['revision'], deleted=False)
        self.assertIsNone(restored['deleted_at'])
        files.change_deleted(self.ctx, item['id'], restored['revision'])
        StoredFile.objects.filter(pk=item['id']).update(deleted_at=timezone.now()-timedelta(days=31))
        live = self.upload(b'live')
        orphan = files.storage().save('files/orphan/blob', SimpleUploadedFile('orphan', b'orphan'))
        fresh = files.storage().save('files/orphan/fresh', SimpleUploadedFile('fresh', b'fresh'))
        past = (timezone.now()-timedelta(days=2)).timestamp()
        os.utime(files.storage().path(orphan), (past, past))
        self.assertEqual(files.cleanup(), 1)
        self.assertFalse(files.storage().exists(orphan)); self.assertTrue(files.storage().exists(fresh))
        self.assertEqual(StoredFile.objects.get().pk, live['id'])
        self.assertTrue(files.storage().exists(FileVersion.objects.get(file_id=live['id']).storage_key))
        self.assertTrue(FileAudit.objects.filter(file_id_value=item['id'], action='deleted').exists())

    def test_type_size_and_database_failure_leave_no_content(self):
        for name in ['evil.exe', 'evil.svg', 'evil.html']:
            with self.assertRaises(ValidationError): files.upload(self.ctx, SimpleUploadedFile(name, b'evil'))
        self.assertEqual(files.filename('../../safe.txt'), 'safe.txt')
        with override_settings(ERP_MAX_FILE_SIZE=4):
            with self.assertRaises(ValidationError): self.upload(b'too large')
        response = self.client.post(self.url(), {'file': [SimpleUploadedFile('one.txt', b'one'), SimpleUploadedFile('two.txt', b'two')]})
        self.assertEqual(response.status_code, 400)
        with patch('platform_core.files.FileVersion.objects.create', side_effect=RuntimeError('database failed')):
            with self.assertRaises(RuntimeError): self.upload()
        self.assertFalse(StoredFile.objects.exists())
        self.assertFalse(any(p.is_file() for p in Path(self.directory.name).rglob('*')))

    @override_settings(ERP_MAX_FILE_SIZE=4)
    def test_file_center_upload_and_new_version_have_no_size_limit(self):
        self.assertIsNone(self.client.get(self.url()).json()['max_size'])
        response = self.client.post(self.url(), {'file': SimpleUploadedFile('large.txt', b'12345')})
        self.assertEqual(response.status_code, 200, response.content)
        item = response.json()['file']
        response = self.client.post(self.url(f"{item['id']}/"), {
            'file': SimpleUploadedFile('larger.txt', b'123456789'), 'revision': item['revision'],
        })
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['file']['size'], 9)

    @override_settings(ERP_MAX_FILE_SIZE=4)
    def test_streamed_bytes_cannot_bypass_default_size_limit(self):
        content = SimpleUploadedFile('small.txt', b'12345')
        content.size = 1
        with self.assertRaises(ValidationError):
            files.upload(self.ctx, content)
