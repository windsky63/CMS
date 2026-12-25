from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase
from . import test_files as fixtures, file_sources, file_folders, files
from .context import Context
from .models import StoredFile


class SourceFolderTests(TransactionTestCase):
    setUp = fixtures.PrivateFilesTests.setUp
    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services.business_table_storage import drop_table
        for table in BusinessTable.objects.all(): drop_table(table)
        self.settings.disable(); self.directory.cleanup()
        super().tearDown()

    def folder(self, name, **extra):
        return file_folders.save(self.ctx, {'name':name, **extra})

    def upload(self, name, **extra):
        return files.upload(self.ctx, SimpleUploadedFile(name,b'source-content'), **extra)

    def test_folder_browse_and_recursive_selection_keep_formats_and_scope(self):
        parent=self.folder('设计资料'); child=self.folder('管道',parent_id=parent['id']);other=self.folder('其他')
        direct=self.upload('A.pcf',folder_id=parent['id']);nested=self.upload('B.IDF',folder_id=child['id'])
        self.upload('readme.txt',folder_id=parent['id']);self.upload('outside.pcf',folder_id=other['id'])
        deleted=self.upload('deleted.pcf',folder_id=parent['id']);files.change_deleted(self.ctx,deleted['id'],deleted['revision'])
        browse=file_sources.listing(self.ctx,{'folder_id':parent['id']})
        self.assertEqual([row['id'] for row in browse['files']],[direct['id']])
        self.assertEqual([row['name'] for row in browse['folders']],['管道'])
        self.assertEqual([row['name'] for row in browse['breadcrumbs']],['设计资料'])
        own=file_sources.listing(self.ctx,{'folder_id':parent['id'],'cursor':'start','recursive':'false'})
        self.assertEqual([row['id'] for row in own['files']],[direct['id']])
        both=file_sources.listing(self.ctx,{'folder_id':parent['id'],'cursor':'start','recursive':'true'})
        self.assertEqual({row['id'] for row in both['files']},{direct['id'],nested['id']})
        self.assertEqual(both['total'],2)
        self.assertEqual(both['files'][1]['folder_name'],'管道')

    def test_cursor_selection_crosses_pages_without_collecting_new_uploads(self):
        folder=self.folder('Batch')
        StoredFile.objects.bulk_create([StoredFile(project=self.project,folder_id=folder['id'],name=f'{index:03}.pcf') for index in range(56)])
        params={'folder_id':folder['id'],'cursor':'start','recursive':'true'}
        first=file_sources.listing(self.ctx,params)
        self.assertEqual(len(first['files']),50)
        late=self.upload('late.pcf',folder_id=folder['id'])
        second=file_sources.listing(self.ctx,{**params,'cursor':first['next_cursor']})
        self.assertEqual(len(second['files']),6)
        self.assertIsNone(second['next_cursor'])
        self.assertNotIn(late['id'],[row['id'] for row in second['files']])
        self.assertEqual(len({row['id'] for row in first['files']+second['files']}),56)
        with self.assertRaises(ValidationError): file_sources.listing(self.ctx,{**params,'folder_id':'root','cursor':first['next_cursor']})

    def test_folder_and_table_permissions_are_rechecked(self):
        table=fixtures.PrivateFilesTests.table(self)
        private=self.folder('私有',table_id=table.pk)
        self.upload('form.pcf',table_id=table.pk,folder_id=private['id'])
        from pipecloud.models import AccessRole
        role=AccessRole.objects.get(name=self.viewer.username);role.permissions=['project.view'];role.save()
        viewer=Context(self.viewer,self.project)
        root=file_sources.listing(viewer,{'folder_id':'root'})
        self.assertEqual(root['scopes'],[{'id':None,'name':'应用文件'}])
        with self.assertRaises(ObjectDoesNotExist):file_sources.listing(viewer,{'folder_id':private['id'],'table_id':table.pk})
        readable=file_sources.listing(self.ctx,{'folder_id':private['id'],'table_id':table.pk,'cursor':'start','recursive':'true'})
        self.assertEqual(readable['total'],1)
        with self.assertRaises(ObjectDoesNotExist):file_sources.listing(self.ctx,{'folder_id':private['id']})
        with self.assertRaises(PermissionDenied):file_sources.listing(Context(self.outsider,self.project),{'folder_id':'root'})

    def test_combined_page_and_foreign_folder_validation(self):
        from .models import FileFolder
        FileFolder.objects.bulk_create([FileFolder(project=self.project,name=f'{index:03}') for index in range(52)])
        own=self.upload('root.pcf')
        first=file_sources.listing(self.ctx,{'folder_id':'root'})
        second=file_sources.listing(self.ctx,{'folder_id':'root','page':2})
        self.assertEqual(len(first['folders'])+len(first['files']),50)
        self.assertEqual(second['files'][0]['id'],own['id'])
        foreign=file_folders.save(Context(self.editor,self.other),{'name':'Foreign'})
        with self.assertRaises(ObjectDoesNotExist):file_sources.listing(self.ctx,{'folder_id':foreign['id']})
