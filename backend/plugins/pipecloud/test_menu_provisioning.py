from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase

from pipecloud.models import ApplicationMenu, BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.application_features import enable_application_plugin
from platform_core.application_menus import flatten
from platform_core.models import ApplicationPlugin
from . import bootstrap, services
from .models import BindingAudit, FormBinding


class PipeCloudMenuProvisioningTests(TransactionTestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_superuser('menu_owner', '', 'Test-password-572348')
        self.project = Project.objects.create(project_name='先有人工业务的项目')

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def enable(self):
        return enable_application_plugin(self.project, self.user, 'pipecloud')

    def test_first_enable_groups_all_roles_and_preserves_manual_records(self):
        manual = forms.save_definition(self.project, {'name': '人工验收', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
        ]})
        record = forms.save_row(self.project, manual.pk, {'schemaRevision': manual.revision, 'values': {'code': 'KEEP-1'}})
        original = {'id': 'manual', 'kind': 'group', 'name': '人工流程', 'children': [
            {'id': 'manual-form', 'kind': 'form', 'name': '人工验收', 'table_id': manual.pk},
        ]}
        ApplicationMenu.objects.create(project=self.project, nodes=[original])
        self.enable()
        menu = ApplicationMenu.objects.get(project=self.project)
        self.assertEqual(menu.nodes[0], original)
        root = next((node for node in menu.nodes if node['id'] == 'pipecloud'), None)
        self.assertIsNotNone(root, '启用后应创建 PipeCloud 分组')
        self.assertEqual(root['name'], 'PipeCloud')
        self.assertEqual(len([node for node in root['children'] if node['kind'] == 'group']), 8)
        self.assertEqual(root['children'][0]['kind'], 'dashboard')
        self.assertEqual(root['children'][0]['id'], 'pipecloud-dashboard')
        bound_ids = set(FormBinding.objects.filter(workspace__project=self.project).values_list('table_id', flat=True))
        placed = [node['table_id'] for node in flatten(root['children']) if node['kind'] == 'form']
        self.assertEqual(set(placed), bound_ids)
        self.assertEqual(len(placed), 45)
        self.assertEqual(manual.rows.get(pk=record.pk).values['code'], 'KEEP-1')

    def test_repeated_enable_does_not_duplicate_or_reorder_menu(self):
        self.enable()
        self.assertTrue(ApplicationMenu.objects.filter(project=self.project).exists(), '启用后应创建表单菜单')
        before = ApplicationMenu.objects.get(project=self.project)
        self.enable()
        after = ApplicationMenu.objects.get(project=self.project)
        self.assertEqual(after.nodes, before.nodes)
        self.assertEqual(after.revision, before.revision)
        self.assertEqual(BusinessTable.objects.filter(project=self.project).count(), 45)
        self.assertEqual(BindingAudit.objects.filter(workspace__project=self.project).count(), 45)

    def test_default_dashboard_uses_public_queries_and_preserves_customization(self):
        from platform_core.context import Context
        from platform_core.models import PluginConfiguration
        from plugins.dashboard.api import query_board
        from .dashboard import provision
        self.enable()
        result = query_board(Context(self.user, self.project))
        self.assertEqual(len(result['widgets']), 13)
        self.assertTrue(all(widget['id'].startswith('ppipecloud_dashboard__') for widget in result['widgets']))
        config = PluginConfiguration.objects.get(project=self.project, plugin_id='dashboard')
        custom = [{**result['widgets'][0], 'title':'人工修改的指标'}]
        config.values = {**config.values, 'widgets':custom}
        config.save()
        self.assertFalse(provision(self.project))
        config.refresh_from_db()
        self.assertEqual(config.values['widgets'], custom)

    def test_upgrade_groups_flat_forms_and_preserves_manually_nested_forms(self):
        self.enable()
        self.assertTrue(ApplicationMenu.objects.filter(project=self.project).exists(), '启用后应创建表单菜单')
        bindings = list(FormBinding.objects.filter(workspace__project=self.project).select_related('table'))
        customized = bindings[0]
        custom_node = {'id': 'custom-bound', 'kind': 'form', 'name': '人工别名', 'table_id': customized.table_id}
        nodes = [{'id': 'custom-group', 'kind': 'group', 'name': '已有子目录', 'children': [custom_node]}]
        nodes += [{'id': f'flat-{item.table_id}', 'kind': 'form', 'name': item.table.name, 'table_id': item.table_id} for item in bindings[1:]]
        ApplicationMenu.objects.filter(project=self.project).update(nodes=nodes)
        ApplicationPlugin.objects.filter(project=self.project, plugin_id='pipecloud').update(initialized_version=1)
        self.enable()
        menu = ApplicationMenu.objects.get(project=self.project)
        self.assertEqual(menu.nodes[0], nodes[0])
        root = next(item for item in menu.nodes if item['id'] == 'pipecloud')
        self.assertEqual(len([item for item in flatten(root['children']) if item['kind'] == 'form']), 44)
        self.assertEqual(len([item for item in flatten(menu.nodes) if item.get('table_id') == customized.table_id]), 1)
        from .models import MenuProvisioningAudit
        self.assertTrue(MenuProvisioningAudit.objects.filter(project=self.project, previous=nodes).exists())

    def test_compatible_named_manual_form_is_not_automatically_adopted(self):
        spec = services.role_spec('WeldCommonData')
        manual = forms.save_definition(self.project, {'name': f'PipeCloud · {spec["name"]}', 'fields': spec['fields']})
        with self.assertLogs('platform_core.applications', level='ERROR'), self.assertRaises(ValidationError):
            self.enable()
        self.assertFalse(FormBinding.objects.filter(table=manual).exists())
        self.assertEqual(ApplicationPlugin.objects.get(project=self.project).initialized_version, 0)
        manual.refresh_from_db()
        self.assertEqual(manual.fields, spec['fields'])

    def test_interruption_after_table_creation_recovers_using_provenance(self):
        original = bootstrap._persist_binding
        calls = []
        def interrupt(*args, **kwargs):
            calls.append(args[2])
            if len(calls) == 2:
                raise RuntimeError('interrupted before binding')
            return original(*args, **kwargs)
        with patch('plugins.pipecloud.bootstrap._persist_binding', side_effect=interrupt):
            with self.assertLogs('platform_core.applications', level='ERROR'), self.assertRaises(ValidationError):
                self.enable()
        before = dict(BusinessTable.objects.filter(project=self.project).values_list('name', 'pk'))
        self.enable()
        self.assertEqual(BusinessTable.objects.filter(project=self.project).count(), 45)
        for name, pk in before.items():
            self.assertEqual(BusinessTable.objects.get(project=self.project, name=name).pk, pk)
