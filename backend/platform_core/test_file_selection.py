from django.core.exceptions import ValidationError, PermissionDenied
from . import test_file_sources as source_fixtures
from django.test import TransactionTestCase
from . import file_selection
from .models import StoredFile
from .context import Context


class LazySelectionTests(TransactionTestCase):
    setUp=source_fixtures.SourceFolderTests.setUp
    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services.business_table_storage import drop_table
        for table in BusinessTable.objects.all(): drop_table(table)
        self.settings.disable();self.directory.cleanup()
        super().tearDown()
    folder=source_fixtures.SourceFolderTests.folder
    upload=source_fixtures.SourceFolderTests.upload
    def rule(self, folder, unit='U'):
        return {'folder_id':folder['id'],'table_id':None,'revision':folder['revision'],'unit':unit}

    def test_manifest_expands_at_submit_and_preview_is_paged(self):
        root=self.folder('Root');child=self.folder('Child',parent_id=root['id']);empty=self.folder('Empty')
        selection={'folders':[self.rule(root),self.rule(empty)]}
        StoredFile.objects.bulk_create([StoredFile(project=self.project,folder_id=child['id'],name=f'{i:03}.pcf') for i in range(54)])
        self.upload('ignored.txt',folder_id=root['id'])
        first=file_selection.preview(self.ctx,[],selection)
        self.assertEqual(first['total'],54);self.assertEqual(len(first['files']),50)
        self.assertEqual(first['files'][0]['folder_path'],[root['id'],child['id']])
        late=self.upload('late.IDF',folder_id=root['id'])
        result=file_selection.manifest(self.ctx,[],selection)
        self.assertEqual(len(result),55);self.assertIn(late['id'],[row['id'] for row in result])
        self.assertTrue(all(row['unit']=='U' for row in result))
        self.assertEqual(file_selection.manifest(self.ctx,[],{'folders':[self.rule(empty)]}),[])

    def test_exclusions_explicit_files_and_units(self):
        root=self.folder('Root');child=self.folder('Child',parent_id=root['id']);grand=self.folder('Grand',parent_id=child['id'])
        direct=self.upload('direct.pcf',folder_id=root['id']);nested=self.upload('nested.idf',folder_id=child['id']);deep=self.upload('deep.pcf',folder_id=grand['id'])
        selection={'folders':[self.rule(root)],'excluded_files':[direct['id']],'excluded_folders':[self.rule(child)]}
        self.assertEqual(file_selection.manifest(self.ctx,[],selection),[])
        explicit={'id':nested['id'],'revision':nested['revision'],'unit':'Explicit'}
        self.assertEqual(file_selection.manifest(self.ctx,[explicit],selection),[explicit])
        selection['folders'].append(self.rule(grand,'Grand'))
        self.assertEqual(file_selection.manifest(self.ctx,[],selection),[{'id':deep['id'],'revision':deep['revision'],'unit':'Grand'}])
        selection={'folders':[self.rule(root)],'units':[explicit]}
        result=file_selection.manifest(self.ctx,[explicit],selection)
        self.assertEqual(len(result),3)
        self.assertEqual(next(row for row in result if row['id']==nested['id'])['unit'],'Explicit')
        selection['units'][0]['revision']+=1
        with self.assertRaises(ValidationError):file_selection.manifest(self.ctx,[],selection)

    def test_revision_and_scope_are_validated_even_for_empty_folders(self):
        root=self.folder('Root');rule=self.rule(root);rule['revision']+=1
        with self.assertRaises(ValidationError):file_selection.manifest(self.ctx,[],{'folders':[rule]})
        with self.assertRaises(PermissionDenied):file_selection.manifest(Context(self.outsider,self.project),[],{'folders':[]})

    def test_root_rule_and_explicit_only_do_not_require_directory_enumeration(self):
        root=self.upload('root.pcf');folder=self.folder('Child');child=self.upload('child.idf',folder_id=folder['id'])
        selection={'folders':[{'folder_id':None,'table_id':None,'unit':'Root'}]}
        self.assertEqual({row['id'] for row in file_selection.manifest(self.ctx,[],selection)},{root['id'],child['id']})
        explicit={'id':child['id'],'revision':child['revision'],'unit':'Child'}
        self.assertEqual(file_selection.manifest(self.ctx,[explicit],{}),[explicit])
        self.assertEqual(file_selection.preview(self.ctx,[],{})['files'],[])
