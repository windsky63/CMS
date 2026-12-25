from io import BytesIO
from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.test import TransactionTestCase
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.core.files.uploadedfile import SimpleUploadedFile
from pipecloud.services import business_tables as forms
from . import test_files as fixtures
from .context import Context
from .models import FileFolder, StoredFile, FileReference, FileAudit
from . import files, file_folders as folders, resumable_uploads as uploads


class FileFolderTests(TransactionTestCase):
    setUp = fixtures.PrivateFilesTests.setUp
    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services.business_table_storage import drop_table
        for table in BusinessTable.objects.all(): drop_table(table)
        self.settings.disable()
        self.directory.cleanup()
        super().tearDown()
    upload = fixtures.PrivateFilesTests.upload
    table = fixtures.PrivateFilesTests.table
    url = fixtures.PrivateFilesTests.url

    def folder(self, name='资料', **kwargs):
        return folders.save(self.ctx, {'name': name, **kwargs})

    def test_nested_folder_http_and_current_page_listing(self):
        root = self.folder()
        nested = self.folder('图纸', parent_id=root['id'])
        item = self.upload(folder_id=nested['id'])
        response = self.client.get(self.url() + '&folder_id=root').json()
        self.assertEqual(response['files'], [])
        self.assertEqual(response['folders'][0]['name'], '资料')
        response = self.client.get(self.url() + f'&folder_id={nested["id"]}').json()
        self.assertEqual([row['id'] for row in response['files']], [item['id']])
        self.assertEqual([row['name'] for row in response['breadcrumbs']], ['资料', '图纸'])
        # Legacy consumers and source pickers continue to see files throughout the scope.
        self.assertEqual(files.listing(self.ctx)['files'][0]['id'], item['id'])
        self.assertEqual(files.readable_listing(self.ctx)['files'][0]['id'], item['id'])

    def test_folder_and_file_pages_have_a_combined_bound(self):
        FileFolder.objects.bulk_create([FileFolder(project=self.project, name=f'{index:03}') for index in range(52)])
        item = self.upload()
        first = files.listing(self.ctx, folder_id='root')
        second = files.listing(self.ctx, page=2, folder_id='root')
        self.assertEqual(first['total'], 53)
        self.assertEqual(len(first['folders'])+len(first['files']), 50)
        self.assertEqual(len(second['folders']), 2)
        self.assertEqual(second['files'][0]['id'], item['id'])

    def test_folder_listing_queries_do_not_grow_with_sibling_count(self):
        self.folder('初始目录')
        with CaptureQueriesContext(connection) as small:
            files.listing(self.ctx, folder_id='root')
        FileFolder.objects.bulk_create([FileFolder(project=self.project, name=f'目录 {index}') for index in range(100)])
        with CaptureQueriesContext(connection) as large:
            result = files.listing(self.ctx, folder_id='root')
        self.assertEqual(len(result['folders']), 50)
        self.assertLessEqual(len(large), len(small)+1)

    def test_folder_tree_cascades_with_its_application(self):
        root = folders.save(Context(self.editor,self.other),{'name':'根'})
        child = folders.save(Context(self.editor,self.other),{'name':'子','parent_id':root['id']})
        files.upload(Context(self.editor,self.other),SimpleUploadedFile('data.txt',b'data'),folder_id=child['id'])
        from . import application_deletion
        confirmation = application_deletion.preview(self.admin,self.other)
        application_deletion.execute(self.admin,self.other,{'confirmation':confirmation['confirmation'],'name':self.other.project_name})
        self.assertFalse(FileFolder.objects.filter(pk__in=[root['id'],child['id']]).exists())

    def test_moving_keeps_content_revision_versions_and_record_references(self):
        item = self.upload()
        target = self.folder()
        table = self.table()
        row = forms.save_row(self.project, table.pk, {'schemaRevision': table.revision, 'values': {'code':'A'}})
        FileReference.objects.create(file_id=item['id'], row=row, field='attachment')
        result = folders.move_files(self.ctx, {'folder_id':target['id'], 'files':[{'id':item['id'],'location_revision':item['location_revision']}]})
        self.assertEqual(result['moved'], 1)
        current = files.get(self.ctx, item['id'])
        self.assertEqual(current.revision, item['revision'])
        self.assertEqual(current.folder_id, target['id'])
        self.assertEqual(current.references.get().row_id, row.pk)
        self.assertEqual(current.versions.count(), 1)
        _, stream = files.download(self.ctx, item['id'])
        try: self.assertEqual(stream.read(), b'first version')
        finally: stream.close()
        self.assertTrue(FileAudit.objects.filter(file_id_value=item['id'],action='moved').exists())
        with self.assertRaises(ValidationError):
            folders.move_files(self.ctx, {'folder_id':None,'files':[{'id':item['id'],'location_revision':item['location_revision']}]})

    def test_scope_permissions_and_cross_scope_references(self):
        folder = self.folder()
        viewer = Context(self.viewer, self.project)
        self.assertEqual(folders.listing(viewer)['total'], 1)
        with self.assertRaises(PermissionDenied): folders.save(viewer, {'name':'拒绝'})
        with self.assertRaises(ObjectDoesNotExist): folders.listing(Context(self.editor,self.other), parent_id=folder['id'])
        with self.assertRaises(ObjectDoesNotExist): self.upload(folder_id=self.folder('其他',table_id=self.table().pk)['id'])
        with self.assertRaises(PermissionDenied): folders.move_files(viewer, {'folder_id':folder['id'],'files':[]})

    def test_names_cycles_stale_revision_and_empty_only_deletion(self):
        root = self.folder()
        nested = self.folder('图纸',parent_id=root['id'])
        with self.assertRaises(ValidationError): self.folder()
        for value in ('../资料', '..', 'a/b', 'a\\b', 'a\x00b'):
            with self.assertRaises(ValidationError): self.folder(value)
        with self.assertRaises(ValidationError): folders.save(self.ctx,{'parent_id':nested['id'],'revision':root['revision']},root['id'])
        with self.assertRaises(ValidationError): folders.remove(self.ctx,root['id'],{'revision':root['revision']})
        updated = folders.save(self.ctx,{'name':'新图纸','revision':nested['revision']},nested['id'])
        with self.assertRaises(ValidationError): folders.remove(self.ctx,nested['id'],{'revision':nested['revision']})
        folders.remove(self.ctx,nested['id'],{'revision':updated['revision']})
        folders.remove(self.ctx,root['id'],{'revision':root['revision']})

    def test_trash_contents_prevent_folder_deletion_and_restore_in_place(self):
        target = self.folder()
        item = self.upload(folder_id=target['id'])
        deleted = files.change_deleted(self.ctx,item['id'],item['revision'])
        with self.assertRaises(ValidationError): folders.remove(self.ctx,target['id'],{'revision':target['revision']})
        self.assertEqual(files.listing(self.ctx,deleted=True)['files'][0]['id'],item['id'])
        files.change_deleted(self.ctx,item['id'],deleted['revision'],deleted=False)
        self.assertEqual(files.listing(self.ctx,folder_id=target['id'])['files'][0]['id'],item['id'])

    def test_search_format_filter_and_batch_move_are_atomic(self):
        target = self.folder()
        first = self.upload()
        second = files.upload(self.ctx,SimpleUploadedFile('plan.pdf',b'%PDF-test'))
        self.assertEqual(files.listing(self.ctx,folder_id='root',extension='.pdf')['files'][0]['id'],second['id'])
        self.assertEqual(files.listing(self.ctx,folder_id='root',search='document')['files'][0]['id'],first['id'])
        with self.assertRaises(ValidationError): folders.move_files(self.ctx,{'folder_id':target['id'],'files':[
            {'id':first['id'],'location_revision':1},{'id':second['id'],'location_revision':9}]})
        self.assertFalse(StoredFile.objects.filter(folder_id=target['id']).exists())

    def test_resumable_uploads_keep_destination_and_do_not_reuse_other_folders(self):
        first, second = self.folder('A'), self.folder('B')
        options={'name':'resume.txt','size':3,'fingerprint':'same'}
        session=uploads.begin(self.ctx,{**options,'folder_id':first['id']})
        another=uploads.begin(self.ctx,{**options,'folder_id':second['id']})
        self.assertNotEqual(session['id'],another['id'])
        with self.assertRaises(ValidationError): folders.remove(self.ctx,first['id'],{'revision':1})
        uploads.append(self.ctx,session['id'],0,BytesIO(b'abc'))
        result=uploads.complete(self.ctx,session['id'])
        self.assertEqual(result['file']['folder_id'],first['id'])
        self.assertEqual(uploads.complete(self.ctx,session['id']),result)

    def test_mixed_move_is_atomic_and_preserves_contents(self):
        first, second, target = self.folder('A'), self.folder('B'), self.folder('Target')
        own = self.upload()
        nested = self.upload(folder_id=first['id'])
        result = folders.move_files(self.ctx, {'folder_id':target['id'],
            'files':[{'id':own['id'],'location_revision':own['location_revision']}],
            'folders':[{'id':first['id'],'revision':first['revision']},{'id':second['id'],'revision':second['revision']}]})
        self.assertEqual(result['moved'],3)
        self.assertEqual(set(FileFolder.objects.filter(parent_id=target['id']).values_list('id',flat=True)),{first['id'],second['id']})
        self.assertEqual(StoredFile.objects.get(pk=own['id']).folder_id,target['id'])
        self.assertEqual(StoredFile.objects.get(pk=nested['id']).folder_id,first['id'])
        self.assertEqual(StoredFile.objects.get(pk=own['id']).revision,own['revision'])

    def test_mixed_move_rejects_stale_conflict_and_cycles_without_partial_writes(self):
        source, target = self.folder('A'), self.folder('Target')
        child = self.folder('Child',parent_id=source['id'])
        own = self.upload()
        body = {'folder_id':target['id'],'files':[{'id':own['id'],'location_revision':own['location_revision']}],
                'folders':[{'id':source['id'],'revision':99}]}
        with self.assertRaises(ValidationError): folders.move_files(self.ctx,body)
        body['folders'][0]['revision']=source['revision']
        for destination in (source['id'],child['id']):
            with self.assertRaises(ValidationError):folders.move_files(self.ctx,{**body,'folder_id':destination})
        self.folder('A',parent_id=target['id'])
        with self.assertRaises(ValidationError):folders.move_files(self.ctx,body)
        self.assertIsNone(StoredFile.objects.get(pk=own['id']).folder_id)
        self.assertIsNone(FileFolder.objects.get(pk=source['id']).parent_id)

    def test_ancestor_selection_carries_selected_descendants_without_flattening(self):
        source, target = self.folder('A'), self.folder('Target')
        child=self.folder('Child',parent_id=source['id'])
        own=self.upload(folder_id=child['id'])
        result=folders.move_files(self.ctx,{'folder_id':target['id'],
            'folders':[{'id':source['id'],'revision':source['revision']},{'id':child['id'],'revision':child['revision']}],
            'files':[{'id':own['id'],'location_revision':own['location_revision']}]})
        self.assertEqual(result['moved'],1)
        self.assertEqual(FileFolder.objects.get(pk=source['id']).parent_id,target['id'])
        self.assertEqual(FileFolder.objects.get(pk=child['id']).parent_id,source['id'])
        self.assertEqual(StoredFile.objects.get(pk=own['id']).folder_id,child['id'])
        self.assertEqual(StoredFile.objects.get(pk=own['id']).location_revision,own['location_revision'])
