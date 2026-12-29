from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from django.utils import timezone
from pipecloud.models import BusinessTable, BusinessTableRow, Project
from . import file_folders, files
from .context import Context
from .descriptions import catalog_descriptions
from .applications import application_catalog
from .models import ApplicationPlugin, FileFolder, FileReference, FileVersion, FormShare, StoredFile


class ApplicationCatalogQueryTests(TestCase):
    def test_feature_registration_queries_stay_bounded_as_catalog_grows(self):
        actor = get_user_model().objects.create_superuser('catalog_orm', '', 'test-password')
        first = Project.objects.create(project_name='First')
        ApplicationPlugin.objects.create(project=first, plugin_id='pipecloud', initialized_version=1)
        with CaptureQueriesContext(connection) as small:
            before = application_catalog(actor)
        self.assertEqual(before[0]['enabled_plugins'], ['pipecloud'])
        Project.objects.bulk_create([Project(project_name=f'Application {index}') for index in range(12)])
        with CaptureQueriesContext(connection) as large:
            after = application_catalog(actor)
        self.assertEqual(len(after), 13)
        self.assertEqual(next(row for row in after if row['id'] == first.pk)['enabled_plugins'], ['pipecloud'])
        self.assertEqual(sum(bool(row['enabled_plugins']) for row in after), 1)
        self.assertLessEqual(len(large), len(small) + 1)

    def test_catalog_does_not_keep_feature_registrations_between_requests(self):
        actor = get_user_model().objects.create_superuser('catalog_fresh', '', 'test-password')
        project = Project.objects.create(project_name='Fresh')
        self.assertEqual(application_catalog(actor)[0]['enabled_plugins'], [])
        ApplicationPlugin.objects.create(project=project, plugin_id='pipecloud', initialized_version=1)
        self.assertEqual(application_catalog(actor)[0]['enabled_plugins'], ['pipecloud'])


class BatchFileReadTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_superuser('files_batch', '', 'test-password')
        self.project = Project.objects.create(project_name='Files')
        self.ctx = Context(self.actor, self.project)
        self.table = BusinessTable.objects.create(project=self.project, name='Attachments', fields=[])

    def make_file(self, **kwargs):
        item = StoredFile.objects.create(project=self.project, table=self.table, name='file.txt', **kwargs)
        FileVersion.objects.create(file=item, number=1, storage_key=f'batch/{item.pk}', size=10,
                                   sha256='a'*64, content_type='text/plain', name=item.name)
        return item

    def test_batch_read_and_versions_do_not_query_per_file(self):
        first = self.make_file()
        with CaptureQueriesContext(connection) as small:
            selected = files.get_many(self.ctx, [first.pk])
            self.assertEqual([version.number for version in selected[first.pk].versions.all()], [1])
        others = [self.make_file() for _ in range(12)]
        with CaptureQueriesContext(connection) as large:
            selected = files.get_many(self.ctx, [first.pk, *(item.pk for item in others)])
            self.assertEqual(sum(len(list(item.versions.all())) for item in selected.values()), 13)
        self.assertLessEqual(len(large), len(small) + 1)

    def test_batch_read_checks_missing_deleted_and_foreign_files(self):
        item = self.make_file(deleted_at=timezone.now())
        with self.assertRaises(ValidationError): files.get_many(self.ctx, [item.pk])
        self.assertEqual(set(files.get_many(self.ctx, [item.pk], include_deleted=True)), {item.pk})
        with self.assertRaises(StoredFile.DoesNotExist): files.get_many(self.ctx, [item.pk+1])
        other = Project.objects.create(project_name='Other')
        foreign = StoredFile.objects.create(project=other, name='foreign.txt')
        with self.assertRaises(PermissionDenied): files.get_many(self.ctx, [foreign.pk])


class SummaryDescriptionTests(TestCase):
    def test_summary_includes_revision_without_loading_fields(self):
        project = Project.objects.create(project_name='Summary')
        table = BusinessTable.objects.create(project=project, name='Table', fields=[], revision=7)
        table = BusinessTable.objects.only('id', 'project_id', 'name', 'revision').get(pk=table.pk)
        with CaptureQueriesContext(connection) as captured:
            result = catalog_descriptions(project, None, [table], statistics=False, summary=True)
        self.assertEqual(result[0]['revision'], 7)
        self.assertLessEqual(len(captured), 1)


class AttachmentSyncQueryTests(TestCase):
    def test_attachment_sync_batches_file_validation_and_reference_creation(self):
        project = Project.objects.create(project_name='Sync')
        table = BusinessTable.objects.create(project=project, name='Records', fields=[
            {'key': 'documents', 'type': 'attachment'}, {'key': 'pictures', 'type': 'attachment'}])
        StoredFile.objects.bulk_create([StoredFile(project=project, table=table, name=f'{i}.txt') for i in range(13)])
        items = list(StoredFile.objects.filter(project=project).order_by('pk'))
        row = BusinessTableRow.all_objects.create(table=table, values={'documents': [items[0].pk]})
        with CaptureQueriesContext(connection) as small:
            files.sync_record(project, table, row, {})
        row.values = {'documents': [item.pk for item in items], 'pictures': [items[0].pk]}
        with CaptureQueriesContext(connection) as large:
            files.sync_record(project, table, row, {'documents': [items[0].pk]})
        self.assertEqual(row.attachments.count(), 14)
        self.assertLessEqual(len(large), len(small) + 2)
        row.values = {'documents': [items[0].pk]}
        files.sync_record(project, table, row, {})
        self.assertEqual(list(row.attachments.values_list('field', 'file_id')), [('documents', items[0].pk)])

    def test_shared_batch_authority_is_fresh_and_readonly_blocks_writes(self):
        actor = get_user_model().objects.create_superuser('shared_batch', '', 'test-password')
        owner = Project.objects.create(project_name='Owner')
        consumer = Project.objects.create(project_name='Consumer')
        table = BusinessTable.objects.create(project=owner, name='Shared', fields=[])
        row = BusinessTableRow.all_objects.create(table=table, values={})
        linked = StoredFile.objects.create(project=owner, name='linked.txt')
        unrelated = StoredFile.objects.create(project=owner, name='private.txt')
        FileReference.objects.create(file=linked, row=row, field='document')
        share = FormShare.objects.create(table=table, project=consumer, mode='read', actor=actor)
        ctx = Context(actor, consumer)
        self.assertEqual(set(files.get_many(ctx, [linked.pk])), {linked.pk})
        with self.assertRaises(PermissionDenied): files.get_many(ctx, [unrelated.pk])
        with self.assertRaises(PermissionDenied): files.get_many(ctx, [linked.pk], write=True)
        share.mode = 'none'; share.save(update_fields=['mode'])
        with self.assertRaises(PermissionDenied): files.get_many(ctx, [linked.pk])


class FolderMoveQueryTests(TestCase):
    def test_batch_folder_move_checks_name_conflicts_with_bounded_reads(self):
        actor = get_user_model().objects.create_superuser('folders_batch', '', 'test-password')
        project = Project.objects.create(project_name='Folders')
        ctx = Context(actor, project)
        target = FileFolder.objects.create(project=project, name='Target')
        folders = [FileFolder.objects.create(project=project, name=f'Folder {index}') for index in range(13)]
        def move(entries):
            return file_folders.move_files(ctx, {'folder_id': target.pk, 'folders': [
                {'id': item.pk, 'revision': 1} for item in entries]})
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(move(folders[:1])['moved_folders'], 1)
        with CaptureQueriesContext(connection) as large:
            self.assertEqual(move(folders[1:])['moved_folders'], 12)
        selects = lambda queries: sum(query['sql'].lstrip().upper().startswith('SELECT') for query in queries)
        self.assertLessEqual(selects(large), selects(small) + 1)
