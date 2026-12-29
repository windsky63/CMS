from copy import deepcopy
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from pipecloud.models import BusinessTable, FormPresentation, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .context import Context
from . import form_templates
from .form_layout import validate_layout


FIELDS = [{'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
          {'key': 'note', 'label': '说明', 'type': 'text', 'required': False, 'unique': False}]
LAYOUT = [{'id': 'instructions', 'type': 'description', 'text': '请填写'},
          {'id': 'basic', 'type': 'columns', 'columns': 2, 'title': '基本信息', 'fields': ['code']},
          {'id': 'extra', 'type': 'tabs', 'pages': [{'title': '详情', 'fields': ['note']}]}]


class FormLayoutTests(TransactionTestCase):
    def setUp(self):
        self.project = Project.objects.create(project_name='Layout tests')
        self.user = get_user_model().objects.create_superuser('layout-admin')

    def tearDown(self):
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        super().tearDown()

    def create(self):
        return forms.save_definition(self.project, {'name': 'Layout', 'fields': FIELDS, 'layout': LAYOUT})

    def test_layout_roundtrip_creates_only_business_fields_and_templates_keep_layout(self):
        table = self.create()
        self.assertEqual(forms.describe(table)['layout'], LAYOUT)
        self.assertEqual(table.presentation.columns, ['code', 'note'])
        self.assertEqual(len(table.fields), 2)
        snapshot = form_templates.save(Context(self.user, self.project), {
            'name': 'Layout template', 'source_table_id': table.pk, 'source_revision': table.revision})
        copied = form_templates.create_form(Context(self.user, self.project), snapshot.pk, {
            'name': 'Copy', 'template_revision': snapshot.revision, 'bindings': {}})
        self.assertEqual(copied.presentation.layout, LAYOUT)

    def test_duplicate_and_unknown_references_are_rejected(self):
        for key in ('code', 'missing'):
            layout = deepcopy(LAYOUT)
            layout[2]['pages'][0]['fields'].append(key)
            with self.assertRaises(ValidationError): validate_layout(layout, FIELDS)

    def test_layout_limits_and_invalid_controls(self):
        for layout in ([{'id': 'bad', 'type': 'unknown'}], LAYOUT * 40,
                       [{'id': 'tabs', 'type': 'tabs', 'pages': []}],
                       [{'id': 'columns', 'type': 'columns', 'columns': 5}]):
            with self.assertRaises(ValidationError): validate_layout(layout, FIELDS)

    def test_stale_revision_cannot_overwrite_layout(self):
        table = self.create()
        forms.save_definition(self.project, {'name': table.name, 'fields': FIELDS, 'layout': [], 'revision': table.revision}, table.pk)
        with self.assertRaises(forms.TableError):
            forms.save_definition(self.project, {'name': table.name, 'fields': FIELDS, 'layout': LAYOUT, 'revision': table.revision}, table.pk)
        self.assertEqual(FormPresentation.objects.get(table=table).layout, [])

    def test_existing_form_without_layout_is_compatible(self):
        table = forms.save_definition(self.project, {'name': 'Legacy', 'fields': FIELDS})
        self.assertEqual(forms.describe(table)['layout'], [])

    def test_legacy_field_deletion_cleans_layout_references(self):
        table = self.create()
        table = forms.save_definition(self.project, {'name': table.name, 'fields': FIELDS[:1], 'revision': table.revision}, table.pk)
        self.assertEqual(table.presentation.layout[2]['pages'][0]['fields'], [])

    def test_removed_date_disables_only_affected_views(self):
        dates = [{'key': 'start', 'type': 'date', 'label': '开始'}, {'key': 'end', 'type': 'date', 'label': '结束'}]
        table = forms.save_definition(self.project, {'name': 'Schedule', 'fields': FIELDS + dates})
        views = {'calendar': {'start': 'start'}, 'gantt': {'start': 'start', 'end': 'end'}}
        FormPresentation.objects.create(table=table, columns=['code'], views=views)
        updated = forms.save_definition(self.project, {'name': table.name, 'fields': FIELDS + dates[:1],
                                                       'revision': table.revision}, table.pk)
        self.assertEqual(updated.presentation.views, {'calendar': {'start': 'start'}})
        self.assertEqual(updated.presentation.revision, 2)

    def test_read_only_user_cannot_save_layout(self):
        table = self.create()
        reader = get_user_model().objects.create_user('layout-reader')
        self.client.force_login(reader)
        response = self.client.patch(f'/api/pipecloud/business-tables/{table.pk}/?project_id={self.project.pk}',
            {'name': table.name, 'fields': FIELDS, 'layout': [], 'revision': table.revision}, content_type='application/json')
        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(FormPresentation.objects.get(table=table).layout, LAYOUT)

    def test_legacy_group_fields_expand_after_a_pure_separator(self):
        result=validate_layout([{'id':'title','type':'group','title':'Title','fields':['code','note']}],FIELDS)
        self.assertEqual(result[0],{'id':'title','type':'group','title':'Title'})
        self.assertEqual([node['key'] for node in result[1:]],['code','note'])
        self.assertEqual(validate_layout(result,FIELDS),result)
