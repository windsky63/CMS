from tempfile import TemporaryDirectory
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from pipecloud.models import Project, BusinessTable, BusinessTableRow
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .context import Context
from .data import DataContext,write,query
from . import files
from .models import FileReference
from .record_lifecycle import delete,restore


class NativeFieldsTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.settings=override_settings(PRIVATE_MEDIA_ROOT=self.directory.name);self.settings.enable()
        self.actor=get_user_model().objects.create_superuser('fields_admin','','Test-password-849372')
        self.project=Project.objects.create(project_name='标准字段')
        self.other=Project.objects.create(project_name='其他应用')
        self.fields=[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]+[
            {'key':key,'label':key,'type':key,'options':['新建','完成']} if key=='enum' else {'key':key,'label':key,'type':key}
            for key in ('integer','money','datetime','enum','json','attachment')]
        self.table=forms.save_definition(self.project,{'name':'标准类型','fields':self.fields})
        self.ctx=DataContext(self.actor,self.project)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        self.settings.disable();self.directory.cleanup();super().tearDown()

    def write(self,values,previous=None):
        return write(self.ctx,self.table.pk,{'schemaRevision':self.table.revision,'values':values,**({'revision':previous['revision']} if previous else {})},previous['id'] if previous else None)

    def upload(self,project=None):
        return files.upload(Context(self.actor,project or self.project),SimpleUploadedFile('document.txt',b'content'))

    def test_native_mysql_storage_and_typed_queries(self):
        row=self.write({'code':'A','integer':'9223372036854775807','money':'12.30','datetime':'2026-12-17T15:30:00+08:00','enum':'新建','json':{'nested':[1,True]}})
        self.assertEqual(row['values']['integer'],'9223372036854775807')
        self.assertEqual(row['values']['datetime'],'2026-12-17T07:30:00.000000+00:00')
        physical=storage.table_model(self.table).objects.get(pk=row['id'])
        self.assertEqual(physical.integer,9223372036854775807);self.assertEqual(physical.money,Decimal('12.30'));self.assertEqual(physical.json,{'nested':[1,True]})
        result=query(self.ctx,self.table.pk,{'filter':{'field':'datetime','op':'gte','value':'2026-12-17T07:00:00Z'}})
        self.assertEqual(result['total'],1)
        summary=query(self.ctx,self.table.pk,{'metrics':[{'name':'sum_money','field':'money','op':'sum'}]})
        self.assertEqual(summary['groups'][0]['sum_money'],Decimal('12.30'))

    def test_invalid_types_are_rejected_without_rows_or_physical_data(self):
        for key,value in [('integer',True),('integer','1.1'),('integer','9223372036854775808'),('money','1.001'),('money','NaN'),('datetime','2026-12-17T12:00'),('enum','不存在'),('json',{'bad':float('nan')}),('attachment',[True]),('attachment',[1,1])]:
            with self.subTest(key=key,value=value),self.assertRaises(forms.TableError):self.write({'code':'bad',key:value})
        self.assertFalse(self.table.rows.exists());self.assertFalse(storage.table_model(self.table).objects.exists())

    def test_json_scalar_string_roundtrip_and_structured_query_bounds(self):
        row=self.write({'code':'A','json':'plain string'})
        self.assertEqual(row['values']['json'],'plain string')
        self.assertEqual(self.write({'json':''},row)['values']['json'],'')
        with self.assertRaises(ValidationError):query(self.ctx,self.table.pk,{'sort':[{'field':'json'}]})
        with self.assertRaises(ValidationError):query(self.ctx,self.table.pk,{'filter':{'field':'attachment','op':'eq','value':1}})

    def test_attachment_values_and_protected_references_commit_together(self):
        item=self.upload()
        row=self.write({'code':'A','attachment':[item['id']]})
        self.assertTrue(FileReference.objects.filter(row_id=row['id'],file_id=item['id'],field='attachment').exists())
        self.assertEqual(query(self.ctx,self.table.pk)['rows'][0]['attachmentFiles']['attachment'][0]['name'],'document.txt')
        with self.assertRaises(ValidationError):files.change_deleted(Context(self.actor,self.project),item['id'],1)
        with self.assertRaises(ValidationError):files.link(Context(self.actor,self.project),item['id'],row['id'],'attachment',remove=True)
        row=self.write({'attachment':[]},row)
        self.assertFalse(FileReference.objects.exists())
        files.change_deleted(Context(self.actor,self.project),item['id'],1)

    def test_attachment_scope_failure_rolls_back_record_and_physical_storage(self):
        foreign=self.upload(self.other)
        with self.assertRaises(ValidationError):self.write({'code':'A','attachment':[foreign['id']]})
        self.assertFalse(self.table.rows.exists());self.assertFalse(storage.table_model(self.table).objects.exists())

    def test_record_trash_restore_preserves_attachment_references(self):
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        item=self.upload();row=self.write({'code':'A','attachment':[item['id']]})
        delete(self.project,self.actor,self.table.pk,row['id'],row['revision'])
        self.assertTrue(FileReference.objects.filter(row_id=row['id']).exists())
        deleted=BusinessTableRow.all_objects.get(pk=row['id'])
        restored=restore(self.project,self.actor,self.table.pk,row['id'],deleted.revision,self.table.revision)
        self.assertEqual(restored.values['attachment'],[item['id']])

    def test_enum_choices_cannot_be_removed_with_existing_records(self):
        self.write({'code':'A','enum':'新建'})
        fields=[{**field,'options':['完成']} if field['type']=='enum' else field for field in self.fields]
        with self.assertRaises(forms.TableError):forms.save_definition(self.project,{'name':self.table.name,'fields':fields,'revision':self.table.revision},self.table.pk)
