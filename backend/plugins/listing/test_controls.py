from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.data import DataContext, write
from platform_core.context import Context
from platform_core import files


class FieldControlTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.settings=override_settings(PRIVATE_MEDIA_ROOT=self.directory.name);self.settings.enable()
        self.user=get_user_model().objects.create_superuser('controls-admin')
        self.app=Project.objects.create(project_name='控件验收');self.ctx=DataContext(self.user,self.app)
        self.fields=[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]
        for key,kind in [('multiline','text'),('radio','enum'),('checkboxes','json'),('images','attachment'),('email','text'),('url','text'),('phone','text'),('rating','number')]:
            field={'key':key,'label':key,'type':kind,'control':f'listing.{key}'}
            if key=='radio':field['options']=['一','二']
            if key=='checkboxes':field['control_options']={'choices':['一','二']}
            self.fields.append(field)
        self.table=forms.save_definition(self.app,{'name':'控件表','fields':self.fields})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        self.settings.disable();self.directory.cleanup();super().tearDown()

    def create(self,**values):
        data=write(self.ctx,self.table.pk,{'schemaRevision':self.table.revision,'values':{'code':'C1',**values}})
        return self.table.rows.get(pk=data['id'])

    def test_controls_persist_using_existing_types(self):
        row=self.create(multiline='第一行\n第二行',radio='一',checkboxes=['二','一'],email='name@example.com',url='https://example.com/path',phone='+86 138-0013-8000',rating='4')
        self.assertEqual(row.values['checkboxes'],['一','二'])
        self.assertEqual(row.values['rating'],'4')
        self.assertEqual(storage.table_model(self.table).objects.get().multiline,'第一行\n第二行')
        self.table.refresh_from_db();self.assertEqual(self.table.fields[3]['control_options'],{'choices':['一','二']})

    def test_invalid_control_values_are_rejected_before_writes(self):
        for values in [{'email':'invalid'},{'url':'javascript:alert(1)'},{'phone':'no-phone'},{'rating':6},{'rating':'1.5'},{'radio':'三'},{'checkboxes':['三']},{'checkboxes':['一','一']},{'checkboxes':{'value':'一'}}]:
            with self.subTest(values=values),self.assertRaises((ValidationError,forms.TableError)):self.create(**values)
        self.assertEqual(self.table.rows.count(),0)

    def test_choices_definition_and_existing_values_are_checked(self):
        self.create(checkboxes=['二'])
        fields=[dict(field) for field in self.table.fields]
        fields[3]={**fields[3],'control_options':{'choices':['一']}}
        with self.assertRaises(forms.TableError):forms.save_definition(self.app,{'name':'控件表','revision':self.table.revision,'fields':fields},self.table.pk)
        self.table.refresh_from_db();self.assertEqual(self.table.revision,1)
        fields[3]['control_options']={'choices':['一','一']}
        with self.assertRaises(forms.TableError):forms.save_definition(self.app,{'name':'重复','revision':1,'fields':fields},self.table.pk)

    def test_images_use_attachment_permissions_and_reject_other_files(self):
        ctx=Context(self.user,self.app)
        image=files.upload(ctx,SimpleUploadedFile('image.png',b'png-data'))
        row=self.create(images=[image['id']]);self.assertEqual(row.values['images'],[image['id']])
        text=files.upload(ctx,SimpleUploadedFile('document.txt',b'text-data'))
        with self.assertRaises((ValidationError,forms.TableError)):self.create(code='C2',images=[text['id']])
        other=Project.objects.create(project_name='其他应用')
        foreign=files.upload(Context(self.user,other),SimpleUploadedFile('other.png',b'png-data'))
        with self.assertRaises((ValidationError,forms.TableError,PermissionDenied)):self.create(code='C3',images=[foreign['id']])
        self.assertEqual(self.table.rows.count(),1)
