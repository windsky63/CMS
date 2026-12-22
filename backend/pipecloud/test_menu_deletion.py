from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from pipecloud.models import Project, BusinessTable, BusinessTableRow, ApplicationMenu, AccessRole, UserProjectRole
from platform_core.models import PluginConfiguration, ConfigurationAudit


class MenuDeletionTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('delete_admin', '', 'Test-password-849372')
        self.designer = get_user_model().objects.create_user('delete_designer')
        self.project = Project.objects.create(project_name='删除验收')
        self.other = Project.objects.create(project_name='其他应用')
        role = AccessRole.objects.create(name='仅设计', permissions=['form.view','form.design'])
        UserProjectRole.objects.create(user=self.designer, project=self.project, role=role)
        self.table = BusinessTable.objects.create(project=self.project, name='待删除表单', fields=[
            {'key':'code','label':'编号','type':'text','unique':True,'required':True}])
        self.row = BusinessTableRow.objects.create(table=self.table, values={'code':'ONE'})
        self.nodes = [{'id':'group','kind':'group','name':'分组','children':[
            {'id':'form','kind':'form','name':'待删除表单','table_id':self.table.pk},
            {'id':'board-one','kind':'dashboard','name':'待删除看板'},
            {'id':'board-two','kind':'dashboard','name':'保留看板'}]},
            {'id':'empty','kind':'group','name':'空分组','children':[]}]
        self.menu = ApplicationMenu.objects.create(project=self.project, nodes=self.nodes)
        self.config = PluginConfiguration.objects.create(project=self.project, plugin_id='dashboard', values={'widgets':[
            {'id':'pboard_one__metric','title':'删除指标','table_id':self.table.pk,'chart':'table','query':{'metrics':[{'name':'count','op':'count'}]}},
            {'id':'pboard_two__metric','title':'保留指标','table_id':self.table.pk,'chart':'table','query':{'metrics':[{'name':'count','op':'count'}]}},
        ]})
        self.url = f'/api/pipecloud/projects/{self.project.pk}/application/'
        self.client.force_login(self.admin)

    def delete(self, node, **extra):
        return self.client.delete(self.url, {'revision':self.menu.revision,'node_id':node,'table_revision':self.table.revision,**extra}, content_type='application/json')

    def test_delete_form_removes_records_and_menu_node(self):
        result = self.delete('form')
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()['deleted_table_id'], self.table.pk)
        self.assertFalse(BusinessTable.objects.filter(pk=self.table.pk).exists())
        self.assertFalse(BusinessTableRow.all_objects.filter(pk=self.row.pk).exists())
        self.menu.refresh_from_db()
        self.assertEqual([node['id'] for node in self.menu.nodes[0]['children']], ['board-one','board-two'])

    def test_delete_default_form_before_any_menu_is_saved(self):
        self.menu.delete()
        result = self.client.delete(self.url, {'revision':0,'node_id':f'form-{self.table.pk}','table_revision':1}, content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        self.assertFalse(BusinessTable.objects.filter(pk=self.table.pk).exists())

    def test_implicit_form_id_cannot_delete_a_differently_registered_node(self):
        result = self.delete(f'form-{self.table.pk}')
        self.assertEqual(result.status_code, 400, result.content)
        self.assertTrue(BusinessTable.objects.filter(pk=self.table.pk).exists())

    def test_delete_dashboard_cleans_only_its_widgets_and_keeps_source_records(self):
        result = self.delete('board-one')
        self.assertEqual(result.status_code, 200, result.content)
        self.config.refresh_from_db()
        self.assertEqual([widget['id'] for widget in self.config.values['widgets']], ['pboard_two__metric'])
        self.assertEqual(ConfigurationAudit.objects.filter(configuration=self.config).count(), 1)
        self.assertTrue(BusinessTableRow.all_objects.filter(pk=self.row.pk).exists())

    def test_delete_empty_group_but_reject_nonempty_group(self):
        self.assertEqual(self.delete('group').status_code, 400)
        self.assertEqual(self.delete('empty').status_code, 200)
        self.menu.refresh_from_db()
        self.assertEqual([node['id'] for node in self.menu.nodes], ['group'])

    def test_permissions_and_cross_application_scope(self):
        self.client.force_login(self.designer)
        self.assertEqual(self.delete('form').status_code, 403)
        self.assertEqual(self.delete('board-one').status_code, 403)
        response = self.client.delete(f'/api/pipecloud/projects/{self.other.pk}/application/', {'revision':1,'node_id':'form','table_revision':1}, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.menu.refresh_from_db()
        self.assertEqual(self.menu.revision, 1)
        self.assertTrue(BusinessTable.objects.filter(pk=self.table.pk).exists())

    def test_menu_and_table_versions_checked_before_deletion(self):
        self.assertEqual(self.delete('form', revision=0).status_code, 400)
        self.assertEqual(self.delete('form', table_revision=0).status_code, 400)
        self.assertTrue(BusinessTable.objects.filter(pk=self.table.pk).exists())
        self.menu.refresh_from_db()
        self.assertEqual(self.menu.revision, 1)

    def test_reference_protection_retains_form_and_menu(self):
        BusinessTable.objects.create(project=self.other, name='引用表', fields=[
            {'key':'ref','label':'引用','type':'text','reference':{'table':f'custom:{self.table.pk}','field':'code'}}])
        result = self.delete('form')
        self.assertEqual(result.status_code, 400, result.content)
        self.assertIn('关联', result.json()['error'])
        self.assertTrue(BusinessTable.objects.filter(pk=self.table.pk).exists())
        self.menu.refresh_from_db()
        self.assertEqual(self.menu.revision, 1)

    def test_cleanup_failure_rolls_back_widgets_and_menu(self):
        with patch('plugins.dashboard.services.boards.ConfigurationAudit.objects.create', side_effect=ValidationError('清理失败')):
            self.assertEqual(self.delete('board-one').status_code, 400)
        self.config.refresh_from_db(); self.menu.refresh_from_db()
        self.assertEqual(len(self.config.values['widgets']), 2)
        self.assertEqual(self.config.revision, 1)
        self.assertEqual(self.menu.revision, 1)

    def test_patch_cannot_bypass_dashboard_cleanup_or_permission(self):
        nodes = [{**self.nodes[0], 'children':[self.nodes[0]['children'][0],self.nodes[0]['children'][2]]},self.nodes[1]]
        self.client.force_login(self.designer)
        self.assertEqual(self.client.patch(self.url, {'revision':1,'nodes':nodes}, content_type='application/json').status_code, 403)
        self.client.force_login(self.admin)
        result = self.client.patch(self.url, {'revision':1,'nodes':nodes}, content_type='application/json')
        self.assertEqual(result.status_code, 200, result.content)
        self.config.refresh_from_db()
        self.assertEqual(len(self.config.values['widgets']), 1)
