from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from pipecloud.models import Project, BusinessTable, ApplicationMenu, FormPresentation, AccessRole, UserProjectRole
from pipecloud.views.application import validate_menu


class ApplicationDesignTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('designer', '', 'Test-pass-63825')
        self.viewer = get_user_model().objects.create_user('viewer')
        self.designer = get_user_model().objects.create_user('member_designer')
        self.project = Project.objects.create(project_name='应用设计')
        self.other = Project.objects.create(project_name='其他应用')
        self.table = BusinessTable.objects.create(project=self.project, name='申请表', fields=[
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'amount', 'label': '金额', 'type': 'number', 'required': False, 'unique': False}])
        self.foreign = BusinessTable.objects.create(project=self.other, name='其他表', fields=[])
        for user, codes in ((self.viewer, ['form.view']), (self.designer, ['form.view', 'form.design'])):
            role = AccessRole.objects.create(name=user.username, permissions=codes)
            UserProjectRole.objects.create(user=user, project=self.project, role=role)
        self.menu_url = f'/api/pipecloud/projects/{self.project.pk}/application/'
        self.settings_url = f'/api/pipecloud/projects/{self.project.pk}/forms/{self.table.pk}/presentation/'

    def write(self, url, body):
        return self.client.patch(url, body, content_type='application/json')

    def test_nested_menu_persistence_and_revision(self):
        self.client.force_login(self.designer)
        nodes = [{'id': 'group', 'name': '采购管理', 'kind': 'group', 'icon':'purchase', 'color':'#2563eb', 'children': [
            {'id': 'sub', 'name': '申请', 'kind': 'group', 'children': [
                {'id': 'form', 'name': '采购申请', 'kind': 'form', 'icon':'document', 'color':'#ff0000', 'table_id': self.table.pk}]}]}]
        self.assertEqual(self.write(self.menu_url, {'revision': 0, 'nodes': nodes}).status_code, 200)
        self.assertEqual(self.client.get(self.menu_url).json()['nodes'], nodes)
        self.assertEqual(self.write(self.menu_url, {'revision': 0, 'nodes': []}).status_code, 400)
        self.assertEqual(ApplicationMenu.objects.get(project=self.project).revision, 1)
        self.assertTrue(BusinessTable.objects.filter(pk=self.table.pk).exists())

    def test_menu_icons_reject_unknown_paths_and_invalid_colors(self):
        node={'id':'g','name':'组','kind':'group','children':[]}
        for values in ({'icon':'<svg>'},{'color':'red'},{'color':'#123'},{'icon':123}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                validate_menu([{**node,**values}],set())

    def test_menu_rejects_foreign_table_and_duplicates(self):
        self.client.force_login(self.admin)
        node = {'id': 'f', 'name': '表单', 'kind': 'form', 'table_id': self.foreign.pk}
        self.assertEqual(self.write(self.menu_url, {'revision': 0, 'nodes': [node]}).status_code, 400)
        node['table_id'] = self.table.pk
        with self.assertRaises(ValidationError): validate_menu([node, {**node, 'id': 'f2'}], {self.table.pk})
        with self.assertRaises(ValidationError): validate_menu([node, node], {self.table.pk})
        self.assertFalse(ApplicationMenu.objects.exists())

    def test_permissions_and_scope(self):
        self.assertEqual(self.client.get(self.menu_url).status_code, 401)
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(self.menu_url).status_code, 200)
        self.assertEqual(self.write(self.menu_url, {'revision': 0, 'nodes': []}).status_code, 403)
        self.assertEqual(self.write(self.settings_url, {}).status_code, 403)
        self.assertEqual(self.client.get(f'/api/pipecloud/projects/{self.other.pk}/application/').status_code, 403)

    def test_presentation_columns_settings_and_conflicts(self):
        self.client.force_login(self.designer)
        for views in ([], {'unknown': {}}, {'calendar': {'start': 'code'}}, {'gantt': {}}, {'kanban': {'group': []}}):
            body = {'columns': ['code'], 'revision': 0, 'views': views}
            self.assertEqual(self.write(self.settings_url, body).status_code, 400)
        body = {'columns': ['amount', 'code'], 'views': {'cards': {}}, 'description': '采购申请说明', 'title_field': 'code', 'revision': 0}
        self.assertEqual(self.write(self.settings_url, body).status_code, 200)
        data = self.client.get(self.menu_url).json()['presentations'][0]
        self.assertEqual(data['columns'], ['amount', 'code'])
        self.assertEqual(data['description'], body['description'])
        self.assertEqual(data['views'], body['views'])
        self.assertEqual(self.write(self.settings_url, body).status_code, 400)
        self.assertEqual(self.write(self.settings_url, {**body, 'revision': 1, 'columns': ['missing']}).status_code, 400)
        self.assertEqual(FormPresentation.objects.get(table=self.table).revision, 1)
        self.assertEqual(self.table.fields[0]['key'], 'code')

    def test_menu_depth_and_presentation_cross_scope(self):
        node = {'id':'leaf', 'kind':'group', 'name':'末级', 'children':[]}
        for i in range(10): node = {'id':str(i), 'kind':'group', 'name':'分组', 'children':[node]}
        with self.assertRaises(ValidationError): validate_menu([node], set())
        self.client.force_login(self.admin)
        foreign_url = f'/api/pipecloud/projects/{self.project.pk}/forms/{self.foreign.pk}/presentation/'
        self.assertEqual(self.write(foreign_url, {'revision': 0}).status_code, 404)
