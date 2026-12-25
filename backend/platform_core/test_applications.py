from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from pipecloud.models import Project, AccessRole, UserProjectRole
from .applications import ensure_applications
from .models import ApplicationPlugin
from .application_features import enable_application_plugin
from .registry import installed
from unittest.mock import patch


class PluginApplicationTests(TestCase):
    def setUp(self):
        # These tests cover catalog routing/permissions; real MySQL DDL is tested by the plugin.
        initializer = patch('plugins.pipecloud.bootstrap.initialize')
        initializer.start(); self.addCleanup(initializer.stop)
        self.admin = get_user_model().objects.create_superuser('app_admin', '', 'Test-password-583729')
        self.member = get_user_model().objects.create_user('app_member')

    def test_home_catalog_does_not_create_an_application_for_optional_features(self):
        self.client.force_login(self.admin)
        first = self.client.get('/api/pipecloud/projects/').json()['rows']
        second = self.client.get('/api/pipecloud/projects/').json()['rows']
        self.assertEqual(first, second)
        self.assertEqual({item['plugin_id'] for item in first},
                         {plugin.id for plugin in installed() if plugin.default_application})
        self.assertFalse(ApplicationPlugin.objects.exists())

    def test_named_user_application_is_not_adopted_or_overwritten(self):
        existing = Project.objects.create(project_name='PipeCloud')
        ensure_applications()
        self.assertFalse(ApplicationPlugin.objects.exists())
        ensure_applications()
        self.assertEqual(Project.objects.filter(project_name='PipeCloud').count(), 1)
        self.assertEqual(Project.objects.get(project_name='PipeCloud').pk, existing.pk)

    def test_erp_membership_controls_visibility_and_disabling_preserves_data(self):
        project = Project.objects.create(project_name='施工项目')
        app = enable_application_plugin(project, self.admin, 'pipecloud')
        self.client.force_login(self.member)
        self.assertEqual(self.client.get('/api/pipecloud/projects/').json()['rows'], [])
        role = AccessRole.objects.create(name='施工成员', permissions=['project.view', 'form.view', 'pipecloud.view'])
        UserProjectRole.objects.create(user=self.member, project=app.project, role=role)
        self.assertEqual(len(self.client.get('/api/pipecloud/projects/').json()['rows']), 1)
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                rows = self.client.get('/api/pipecloud/projects/').json()['rows']
                self.assertEqual([row['id'] for row in rows], [project.pk])
                self.assertEqual(rows[0]['enabled_plugins'], [])
                self.assertTrue(Project.objects.filter(pk=app.project_id).exists())
            finally:
                installed.cache_clear()

    def test_anonymous_requests_do_not_provision_application(self):
        self.assertEqual(self.client.get('/api/pipecloud/projects/').status_code, 401)
        self.assertFalse(ApplicationPlugin.objects.exists())

    def test_compatible_creation_request_enables_feature_and_keeps_host_visible(self):
        self.client.force_login(self.admin)
        result = self.client.post('/api/pipecloud/projects/', {'name': '第二施工项目', 'plugin_id': 'pipecloud'}, content_type='application/json')
        self.assertEqual(result.status_code, 201)
        item = result.json()
        self.assertEqual(item['enabled_plugins'], ['pipecloud'])
        self.assertNotIn('plugin_id', item)
        self.assertEqual(item['plugin_entries']['pipecloud'], f'/pipecloud?project_id={item["id"]}')
        catalog = self.client.get('/api/pipecloud/projects/').json()['rows']
        self.assertIn(item['id'], [row['id'] for row in catalog])
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                self.assertIn(item['id'], [row['id'] for row in self.client.get('/api/pipecloud/projects/').json()['rows']])
            finally:
                installed.cache_clear()

    def test_scope_is_unambiguous_even_for_administrators(self):
        self.client.force_login(self.admin)
        first = Project.objects.create(project_name='一')
        second = Project.objects.create(project_name='二')
        for path in ('business-tables/', 'accounts/me/', 'platform/jobs/', 'platform/files/'):
            with self.subTest(path=path):
                url = f'/api/pipecloud/{path}?project_id={first.pk}&project_id={second.pk}'
                self.assertEqual(self.client.get(url).status_code, 400)
        url = f'/api/pipecloud/projects/{first.pk}/application/?project_id={second.pk}'
        self.assertEqual(self.client.get(url).status_code, 400)

    def test_disabled_feature_does_not_disable_its_host_application(self):
        self.client.force_login(self.admin)
        first = Project.objects.create(project_name='默认应用')
        second = Project.objects.create(project_name='其他项目')
        plain = Project.objects.create(project_name='普通应用')
        enable_application_plugin(first, self.admin, 'pipecloud')
        enable_application_plugin(second, self.admin, 'pipecloud')
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                for app in (first, second):
                    for path in ('business-tables/', 'platform/jobs/', 'platform/files/', f'projects/{app.pk}/application/'):
                        with self.subTest(path=path, app=app):
                            url = f'/api/pipecloud/{path}?project_id={app.pk}'
                            self.assertEqual(self.client.get(url).status_code, 200)
                self.assertEqual(self.client.get(f'/api/pipecloud/business-tables/?project_id={plain.pk}').status_code, 200)
            finally:
                installed.cache_clear()
        self.assertEqual(self.client.get(f'/api/pipecloud/business-tables/?project_id={second.pk}').status_code, 200)

    def test_unknown_plugin_does_not_create_plain_application(self):
        self.client.force_login(self.admin)
        result = self.client.post('/api/pipecloud/projects/', {'name': '不能创建', 'plugin_id': 'missing'}, content_type='application/json')
        self.assertEqual(result.status_code, 400)
        self.assertFalse(Project.objects.filter(project_name='不能创建').exists())
