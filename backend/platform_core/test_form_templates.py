from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TransactionTestCase
from pipecloud.models import Project, AccessRole, UserProjectRole, BusinessTable, BusinessTableRow, FormPresentation
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .context import Context
from .models import FormTemplate, Dictionary, RoleScopePolicy, RoleApplicationAccess, AccountRole
from .record_context import mutation
from . import form_templates as templates

FIELDS=[{'key':'code','label':'编号','type':'text','required':True,'unique':True},
        {'key':'quantity','label':'数量','type':'integer','required':False,'unique':False}]


class FormTemplateTests(TransactionTestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('template-admin')
        self.user=get_user_model().objects.create_user('template-designer')
        self.reader=get_user_model().objects.create_user('template-reader')
        self.source=Project.objects.create(project_name='Source')
        self.target=Project.objects.create(project_name='Target')
        role=AccessRole.objects.create(name='Designer',permissions=['project.view','form.view','form.design'])
        for app in (self.source,self.target):UserProjectRole.objects.create(user=self.user,project=app,role=role)
        UserProjectRole.objects.create(user=self.reader,project=self.target,role=AccessRole.objects.create(name='Reader',permissions=['project.view','form.view']))
        self.ctx=Context(self.user,self.source)
        self.destination=Context(self.user,self.target)
        self.table=forms.save_definition(self.source,{'name':'Source form','fields':FIELDS})
        self.client.force_login(self.user)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def snapshot(self):
        return templates.save(self.ctx,{'name':'Reusable form','source_table_id':self.table.pk,'source_revision':self.table.revision})

    def test_snapshot_copies_structure_and_presentation_but_no_data_or_access(self):
        BusinessTableRow.objects.create(table=self.table,values={'code':'private','quantity':42})
        FormPresentation.objects.create(table=self.table,columns=['quantity','code'],description='Form description',title_field='code',views={'cards':{}})
        item=self.snapshot()
        self.assertEqual(item.definition['fields'],self.table.fields)
        self.assertNotIn('private',str(item.definition))
        self.assertNotIn('source_table_id',item.definition)
        created=templates.create_form(self.destination,item.pk,{'name':'Copied form','template_revision':1})
        self.assertEqual(created.fields,self.table.fields)
        self.assertEqual(created.project_id,self.target.pk)
        self.assertEqual(created.rows.count(),0)
        self.assertEqual(created.presentation.columns,['quantity','code'])
        self.assertEqual(created.presentation.views,{'cards':{}})
        self.assertEqual(created.presentation.description,'Form description')
        self.assertEqual(created.presentation.title_field,'code')
        templates.remove(self.ctx,item.pk,1)
        self.assertTrue(BusinessTable.objects.filter(pk=created.pk).exists())

    def test_create_template_without_creating_a_business_table(self):
        before=BusinessTable.objects.count()
        item=templates.save(self.ctx,{'name':'Designed template','fields':FIELDS})
        self.assertEqual(BusinessTable.objects.count(),before)
        self.assertEqual(item.definition['version'],1)
        with self.assertRaises(forms.TableError):templates.save(self.ctx,{'name':'Invalid','fields':[{'key':'x','label':'X','type':'text'}]})

    def test_layout_order_survives_saved_records_and_template_copy(self):
        row=forms.save_row(self.source,self.table.pk,{'schemaRevision':1,'values':{'code':'KEEP','quantity':2}})
        fields=[{**FIELDS[1],'layout':{'span':6,'start_row':True}},{**FIELDS[0],'layout':{'span':6}}]
        with mutation(self.user,self.source):
            self.table=forms.save_definition(self.source,{'name':self.table.name,'fields':fields,'revision':self.table.revision},self.table.pk)
        self.assertEqual([field['key'] for field in self.table.fields],['quantity','code'])
        self.assertEqual([field['layout']['span'] for field in self.table.fields],[6,6])
        row.refresh_from_db()
        self.assertEqual(row.values['code'],'KEEP')
        item=self.snapshot()
        created=templates.create_form(self.destination,item.pk,{'name':'Layout copy','template_revision':1})
        self.assertEqual(created.fields,self.table.fields)
        for layout in ({'span':5},{'span':True},{'span':'6'},{'span':6,'css':'bad'},{'span':6,'start_row':'yes'},None):
            with self.subTest(layout=layout),self.assertRaises(forms.TableError):
                forms.validate_fields(self.source,[{**FIELDS[0],'layout':layout}])

    def test_references_require_explicit_mapping_and_target_permission(self):
        ref=forms.save_definition(self.source,{'name':'Private relation','fields':[FIELDS[0]]})
        fields=[*FIELDS,{'key':'related','label':'关联编号','type':'text','reference':{'table':forms.custom_key(ref),'field':'code'}},
                {'key':'related_label','label':'关联联动','type':'text','lookup':{'source':'related','field':'code'}}]
        self.table=forms.save_definition(self.source,{'name':self.table.name,'fields':fields,'revision':1},self.table.pk)
        item=self.snapshot()
        token=item.definition['dependencies'][0]['key']
        self.assertEqual(item.definition['fields'][2]['reference']['table'],token)
        with self.assertRaises(ValidationError):templates.create_form(self.destination,item.pk,{'name':'Unmapped','template_revision':1})
        with self.assertRaises(forms.TableError):templates.create_form(self.destination,item.pk,{'name':'Foreign target','template_revision':1,'bindings':{token:forms.custom_key(ref)}})
        target=forms.save_definition(self.target,{'name':'Target relation','fields':[FIELDS[0]]})
        created=templates.create_form(self.destination,item.pk,{'name':'Mapped form','template_revision':1,'bindings':{token:forms.custom_key(target)}})
        self.assertEqual(created.fields[2]['reference']['table'],forms.custom_key(target))
        self.assertEqual(created.fields[3]['lookup'],{'source':'related','field':'code'})

    def test_source_revision_owner_and_http_permissions(self):
        with self.assertRaises(ValidationError):templates.save(self.ctx,{'name':'Stale','source_table_id':self.table.pk,'source_revision':0})
        with self.assertRaises(BusinessTable.DoesNotExist):templates.save(self.destination,{'name':'Foreign','source_table_id':self.table.pk,'source_revision':1})
        item=self.snapshot()
        with self.assertRaises(ValidationError):templates.create_form(self.destination,item.pk,{'name':'Stale','template_revision':0})
        url=f'/api/pipecloud/platform/form-templates/?project_id={self.target.pk}'
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).status_code,403)
        self.assertEqual(self.client.post(url,{'name':'No','fields':FIELDS},content_type='application/json').status_code,403)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).json()['total'],1)
        self.assertEqual(self.client.post(url,{'name':item.name,'fields':FIELDS},content_type='application/json').status_code,409)
        another=get_user_model().objects.create_user('other-designer')
        role=AccessRole.objects.create(name='Another designer',permissions=['project.view','form.view','form.design'])
        UserProjectRole.objects.create(user=another,project=self.target,role=role)
        with self.assertRaises(PermissionDenied):templates.remove(Context(another,self.target),item.pk,1)

    def test_invalid_dictionary_and_ddl_failure_do_not_leave_partial_forms(self):
        dictionary=Dictionary.objects.create(code='units',name='Units',items=[{'key':'m','label':'M','active':True}])
        item=templates.save(self.ctx,{'name':'Dictionary template','fields':[*FIELDS,{'key':'unit','label':'单位','type':'dictionary','dictionary':{'scope':'global','code':'units'}}]})
        dictionary.delete()
        with self.assertRaises(Dictionary.DoesNotExist):templates.create_form(self.destination,item.pk,{'name':'Missing dictionary','template_revision':1})
        self.assertFalse(BusinessTable.objects.filter(project=self.target).exists())
        item=self.snapshot()
        with patch('pipecloud.services.business_table_storage.sync_structure',side_effect=RuntimeError('DDL unavailable')):
            with self.assertRaises(RuntimeError):templates.create_form(self.destination,item.pk,{'name':'Failed form','template_revision':1})
        self.assertFalse(BusinessTable.objects.filter(name='Failed form').exists())
        self.assertFalse(FormPresentation.objects.exists())

    def test_limited_designer_cannot_create_whole_application_forms(self):
        user=get_user_model().objects.create_user('limited-designer')
        role=AccessRole.objects.create(name='Limited',permissions=['project.view','form.view','form.design'])
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.source,tables=[self.table.pk])
        AccountRole.objects.create(user=user,role=role)
        ctx=Context(user,self.source)
        item=templates.save(ctx,{'name':'Limited source','source_table_id':self.table.pk,'source_revision':1})
        with self.assertRaises(PermissionDenied):templates.create_form(ctx,item.pk,{'name':'No access','template_revision':1})
