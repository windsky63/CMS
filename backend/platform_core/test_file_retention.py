from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from pipecloud.models import Project
from .context import Context
from . import files, file_retention
from .models import FileAudit, FileRetentionPolicy, StoredFile


class FileRetentionTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.directory.name)
        self.override.enable()
        self.user = get_user_model().objects.create_superuser('retention-admin')
        self.reader = get_user_model().objects.create_user('retention-reader')
        self.project = Project.objects.create(project_name='Retention test')
        self.ctx = Context(self.user, self.project)

    def tearDown(self):
        self.override.disable()
        self.directory.cleanup()
        super().tearDown()

    def expired_file(self, days=31):
        item = files.upload(self.ctx, SimpleUploadedFile('old.txt', b'private content'))
        files.change_deleted(self.ctx, item['id'], item['revision'])
        StoredFile.objects.filter(pk=item['id']).update(deleted_at=timezone.now()-timedelta(days=days))
        return item['id']

    def test_defaults_expiration_physical_removal_and_hourly_schedule(self):
        pk = self.expired_file()
        key = StoredFile.objects.get(pk=pk).versions.get().storage_key
        recent = self.expired_file(29)
        live = files.upload(self.ctx, SimpleUploadedFile('live.txt', b'live'))['id']
        self.assertEqual(file_retention.payload()['days'], 30)
        self.assertTrue(file_retention.run_due())
        self.assertFalse(StoredFile.objects.filter(pk=pk).exists())
        self.assertFalse(files.storage().exists(key))
        self.assertTrue(FileAudit.objects.filter(file_id_value=pk, action='purge').exists())
        self.assertEqual(StoredFile.objects.filter(pk__in=[recent,live]).count(), 2)
        with patch('platform_core.files.cleanup') as cleanup:
            self.assertFalse(file_retention.run_due())
        cleanup.assert_not_called()

    def test_configuration_is_global_admin_only_and_revisions_checked(self):
        url = '/api/pipecloud/platform/files/retention/'
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).json()['days'], 30)
        self.assertEqual(self.client.patch(url, {'days': 7, 'revision': 1}, content_type='application/json').status_code, 403)
        self.client.force_login(self.user)
        for value in (True, 0, -1, 3651, '7', 2.5):
            self.assertEqual(self.client.patch(url, {'days': value, 'revision': 1}, content_type='application/json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'days': 60, 'revision': 1}, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.patch(url, {'days': 7, 'revision': 1}, content_type='application/json').status_code, 400)
        pk = self.expired_file()
        file_retention.run_due()
        self.assertTrue(StoredFile.objects.filter(pk=pk).exists())
        file_retention.configure(self.user, {'days': 7, 'revision': 2})
        self.assertTrue(file_retention.run_due())
        self.assertFalse(StoredFile.objects.filter(pk=pk).exists())

    def test_cleanup_rechecks_deletion_age_after_selection(self):
        pk = self.expired_file()
        original = StoredFile.objects.select_for_update
        def restore_age(*args, **kwargs):
            StoredFile.objects.filter(pk=pk).update(deleted_at=timezone.now())
            return original(*args, **kwargs)
        with patch.object(StoredFile.objects, 'select_for_update', side_effect=restore_age):
            self.assertEqual(files.cleanup(), 0)
        self.assertTrue(StoredFile.objects.filter(pk=pk).exists())

    def test_failure_does_not_mark_cleanup_complete(self):
        with patch('platform_core.files.cleanup', side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError): file_retention.run_due()
        self.assertIsNone(FileRetentionPolicy.objects.get(pk=1).last_cleanup_at)

    def test_protected_or_referenced_expired_files_are_retained(self):
        from pipecloud.models import BusinessTable, BusinessTableRow
        from .models import BooleanFieldUpgrade, FileReference
        table = BusinessTable.objects.create(project=self.project, name='Protected attachments')
        row = BusinessTableRow.objects.create(table=table, values={})
        referenced, backup = self.expired_file(), self.expired_file()
        FileReference.objects.create(file_id=referenced, row=row, field='attachment')
        BooleanFieldUpgrade.objects.create(table=table, actor=self.user, field_key='flag', backup_id=backup, fingerprint='test')
        self.assertEqual(files.cleanup(), 0)
        self.assertEqual(StoredFile.objects.count(), 2)
