from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from pipecloud.models import AccessRole, ApplicationMenu, Project, UserProjectRole
from .applications import application_catalog, require_application
from .registry import installed


class ApplicationFeatureTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('feature_admin', '', 'Test-password-673829')
        self.member = get_user_model().objects.create_user('feature_member')
        self.project = Project.objects.create(project_name='已有人工表单的项目')
        self.other = Project.objects.create(project_name='另一个项目')
        self.menu = ApplicationMenu.objects.create(project=self.project, nodes=[
            {'id': 'manual', 'kind': 'group', 'name': '人工业务', 'children': []},
        ])
        self.initializer = patch('plugins.pipecloud.bootstrap.initialize')
        self.initialize = self.initializer.start()
        self.addCleanup(self.initializer.stop)
        self.client.force_login(self.admin)

    def endpoint(self, project=None):
        return f'/api/pipecloud/projects/{(project or self.project).pk}/plugins/pipecloud/enable/'

    def test_existing_application_can_enable_feature_without_replacing_menu_or_project(self):
        response = self.client.post(self.endpoint(), {}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['id'], self.project.pk)
        self.assertIn('pipecloud', response.json()['enabled_plugins'])
        self.assertEqual(response.json()['plugin_entries']['pipecloud'], f'/pipecloud?project_id={self.project.pk}')
        self.assertNotIn('plugin_id', response.json())
        self.assertNotIn('entry_path', response.json())
        self.assertEqual(Project.objects.count(), 2)
        self.menu.refresh_from_db()
        self.assertEqual(self.menu.nodes[0]['id'], 'manual')
        require_application(self.project, self.admin, 'pipecloud')

    def test_repeated_enable_does_not_repeat_initialization(self):
        self.assertEqual(self.client.post(self.endpoint()).status_code, 200)
        self.assertEqual(self.client.post(self.endpoint()).status_code, 200)
        self.assertEqual(self.initialize.call_count, 1)

    def test_failed_initialization_is_retryable_and_not_advertised_as_ready(self):
        self.initialize.side_effect = RuntimeError('temporary failure')
        self.assertEqual(self.client.post(self.endpoint()).status_code, 400)
        item = next(item for item in application_catalog(self.admin) if item['id'] == self.project.pk)
        self.assertNotIn('pipecloud', item['enabled_plugins'])
        self.initialize.side_effect = None
        self.assertEqual(self.client.post(self.endpoint()).status_code, 200)
        self.assertEqual(Project.objects.count(), 2)

    def test_list_available_features_does_not_enable_them(self):
        response = self.client.get(f'/api/pipecloud/projects/{self.project.pk}/plugins/')
        self.assertEqual(response.status_code, 200)
        feature = next(item for item in response.json()['features'] if item['id'] == 'pipecloud')
        self.assertFalse(feature['enabled'])
        self.assertTrue(feature['can_enable'])
        self.assertFalse(self.project.business_tables.exists())
        self.initialize.assert_not_called()

    def test_application_catalog_does_not_create_default_pipecloud_application(self):
        self.assertEqual(self.client.get('/api/pipecloud/projects/').status_code, 200)
        from .models import PluginApplication
        self.assertFalse(PluginApplication.objects.filter(plugin_id='pipecloud').exists())
        self.assertEqual(
            set(Project.objects.exclude(pk__in=[self.project.pk, self.other.pk])
                .values_list('plugin_application__plugin_id', flat=True)),
            {plugin.id for plugin in installed() if plugin.default_application},
        )
        self.initialize.assert_not_called()

    def test_member_requires_all_configuration_permissions(self):
        role = AccessRole.objects.create(name='feature_reader', permissions=['project.view', 'form.view', 'project.edit', 'form.design'])
        UserProjectRole.objects.create(user=self.member, project=self.project, role=role)
        self.client.force_login(self.member)
        self.assertEqual(self.client.post(self.endpoint()).status_code, 403)
        role.permissions.append('pipecloud.configure')
        role.save()
        self.assertEqual(self.client.post(self.endpoint()).status_code, 200)
        self.assertEqual(self.client.post(self.endpoint(self.other)).status_code, 403)

    def test_disabling_global_plugin_preserves_application_and_manual_form_access(self):
        self.assertEqual(self.client.post(self.endpoint()).status_code, 200)
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                catalog = self.client.get('/api/pipecloud/projects/').json()['rows']
                item = next(item for item in catalog if item['id'] == self.project.pk)
                self.assertEqual(item['enabled_plugins'], [])
                self.assertEqual(self.client.get(f'/api/pipecloud/projects/{self.project.pk}/application/').status_code, 200)
                self.assertIn(self.client.get('/api/pipecloud/pipecloud/business/summary/', {'project_id': self.project.pk}).status_code, (403, 404))
            finally:
                installed.cache_clear()

    def test_route_and_query_scope_must_match(self):
        response = self.client.post(f'{self.endpoint()}?project_id={self.other.pk}')
        self.assertEqual(response.status_code, 400)
        self.initialize.assert_not_called()

    def test_legacy_registration_upgrade_preserves_ids_and_is_idempotent(self):
        from importlib import import_module
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection
        from .models import ApplicationInstance, ApplicationPlugin, PluginApplication
        PluginApplication.objects.create(project=self.project, plugin_id='pipecloud', initialized_version=2)
        ApplicationInstance.objects.create(project=self.other, plugin_id='pipecloud', initialized_version=1)
        upgrade = import_module('platform_core.migrations.0021_application_plugin').migrate_pipecloud_registrations
        for _ in range(2):
            upgrade(apps, SimpleNamespace(connection=connection))
        self.assertEqual(set(ApplicationPlugin.objects.values_list('project_id', 'initialized_version')),
                         {(self.project.pk, 2), (self.other.pk, 1)})
        self.assertEqual(Project.objects.count(), 2)

    def test_catalog_never_applies_schema_upgrades_to_an_already_enabled_feature(self):
        from .models import ApplicationPlugin
        registration = ApplicationPlugin.objects.create(project=self.project, plugin_id='pipecloud', initialized_version=1)
        response = self.client.get('/api/pipecloud/projects/')
        self.assertEqual(response.status_code, 200)
        self.initialize.assert_not_called()
        registration.refresh_from_db()
        self.assertEqual(registration.initialized_version, 1)
        item = next(row for row in response.json()['rows'] if row['id'] == self.project.pk)
        self.assertIn('pipecloud', item['enabled_plugins'])
        require_application(self.project, self.admin, 'pipecloud')

    def test_existing_feature_version_keeps_original_member_edit_permission(self):
        from .models import ApplicationPlugin
        ApplicationPlugin.objects.create(project=self.project, plugin_id='pipecloud', initialized_version=1)
        role = AccessRole.objects.create(name='existing_feature_editor', permissions=['project.view', 'project.edit', 'form.view', 'pipecloud.view'])
        UserProjectRole.objects.create(user=self.member, project=self.project, role=role)
        self.client.force_login(self.member)
        response = self.client.patch(f'/api/pipecloud/projects/{self.project.pk}/', {'name': '原权限仍可使用'}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
