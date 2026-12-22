from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase

from pipecloud.models import AccessRole, OperationLog, Project, UserProjectRole
from platform_core.models import ApplicationPlugin
from . import services


class ApplicationScopeTests(TestCase):
    root = '/api/pipecloud/'
    business = root + 'pipecloud/business/'

    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('app_owner', '', 'test-password-582734')
        self.user = get_user_model().objects.create_user('app_reader')
        self.client.force_login(self.admin)
        self.default = Project.objects.create(project_name='默认')
        ApplicationPlugin.objects.create(project=self.default, plugin_id='pipecloud', initialized_version=3)
        self.second = Project.objects.create(project_name='二期')
        ApplicationPlugin.objects.create(project=self.second, plugin_id='pipecloud', initialized_version=3)
        self.plain = Project.objects.create(project_name='普通应用')

    def grant(self, app, name, *codes):
        role = AccessRole.objects.create(name=name, permissions=list(codes))
        UserProjectRole.objects.create(user=self.user, project=app, role=role)

    def test_plain_application_is_not_a_business_workspace_even_for_admin(self):
        for url in (self.root + 'pipecloud/', self.business + 'summary/'):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url, {'project_id': self.plain.pk}).status_code, 403)
        with self.assertRaises(PermissionDenied):
            services.config(self.plain, self.admin)
        self.assertFalse(self.plain.business_tables.exists())

    def test_conflicting_ids_and_unscoped_writes_do_not_use_default(self):
        url = f'{self.root}projects/{self.default.pk}/?project_id={self.second.pk}'
        response = self.client.patch(url, {'name': '误修改'}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.default.refresh_from_db()
        self.assertEqual(self.default.project_name, '默认')
        result = self.client.post(self.business + 'material-locking/release/', {}, content_type='application/json')
        self.assertEqual(result.status_code, 400)
        result = self.client.post(self.root + 'platform/jobs/?project_id=' + str(self.plain.pk),
                                  {'kind': 'pipecloud.initialize', 'payload': {}}, content_type='application/json')
        self.assertEqual(result.status_code, 403)

    def test_removed_private_routes(self):
        for path in ('projects/', 'projects/1/', 'business/jobs/1/', 'initialization/cancel/', 'run/material-locking/',
                     'file-parser/jobs/1/', 'file-parser/jobs/latest-result/', 'uploads/file-parser-parse/'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(self.business + path, {'project_id': self.default.pk}).status_code, 404)

    def test_catalog_checks_all_permissions_on_each_application(self):
        self.grant(self.default, '查看业务', 'project.view', 'pipecloud.view', 'form.view')
        self.grant(self.second, '只有项目权限', 'project.view')
        self.client.force_login(self.user)
        url = self.root + 'projects/'
        self.assertEqual([p['id'] for p in self.client.get(url).json()['rows'] if p.get('plugin_entries', {}).get('pipecloud')], [self.default.pk])
        self.grant(self.second, '补充业务权限', 'pipecloud.view', 'form.view')
        self.assertEqual([p['id'] for p in self.client.get(url).json()['rows'] if p.get('plugin_entries', {}).get('pipecloud')], [self.default.pk, self.second.pk])

    @patch('plugins.pipecloud.bootstrap.initialize')
    def test_dates_and_names_are_shared_without_erasing_omitted_fields(self, initialize):
        body = {'plugin_id': 'pipecloud', 'name': ' 新项目 ', 'start_date': '2026-12-01'}
        result = self.client.post(self.root + 'projects/', body, content_type='application/json')
        self.assertEqual(result.status_code, 201)
        project_id = result.json()['id']
        url = f'{self.root}projects/{project_id}/'
        self.assertEqual(self.client.get(url).json()['start_date'], body['start_date'])
        self.assertEqual(initialize.call_args.args[0].start_date.isoformat(), body['start_date'])
        changed = self.client.patch(url, {'name': '一期'}, content_type='application/json')
        self.assertEqual(changed.json()['start_date'], body['start_date'])
        self.assertEqual(OperationLog.objects.filter(project_id_value=project_id, succeeded=True).count(), 2)
        self.assertEqual(self.client.patch(url, {'start_date': None}, content_type='application/json').status_code, 200)
        self.assertIsNone(self.client.get(url).json()['start_date'])
        for invalid in ('2026-02-30', [], False):
            result = self.client.post(self.root + 'projects/', {'name': '无效', 'start_date': invalid}, content_type='application/json')
            self.assertEqual(result.status_code, 400)
        self.assertFalse(Project.objects.filter(project_name='无效').exists())

    def test_member_edit_is_scoped_and_does_not_grant_admin_access(self):
        self.grant(self.default, '项目编辑', 'project.view', 'form.view', 'project.edit', 'pipecloud.view')
        self.client.force_login(self.user)
        path = f'{self.root}projects/{self.default.pk}/'
        self.assertEqual(self.client.patch(path, {'name': '改名'}, content_type='application/json').status_code, 200)
        self.assertEqual(self.client.delete(path).status_code, 403)
        self.grant(self.plain, '普通应用编辑', 'project.edit', 'project.view', 'pipecloud.view', 'form.view')
        self.grant(self.second, '无业务权限', 'project.edit', 'project.view')
        for app in (self.plain, self.second):
            path = f'{self.root}projects/{app.pk}/'
            self.assertEqual(self.client.patch(path, {'name': '管理'}, content_type='application/json').status_code, 200)
