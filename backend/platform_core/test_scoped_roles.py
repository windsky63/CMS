from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from pipecloud.models import AccessRole, ApplicationMenu, BusinessTable, Project, UserProjectRole


class ScopedRoleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.admin = get_user_model().objects.create_superuser('scope_admin', '', 'Test-password-39481')
        self.client.force_login(self.admin)
        self.project = Project.objects.create(project_name='Scope application')
        self.a = BusinessTable.objects.create(project=self.project, name='A', fields=[])
        self.b = BusinessTable.objects.create(project=self.project, name='B', fields=[])
        ApplicationMenu.objects.create(project=self.project, nodes=[{'id': 'group', 'name': 'Group', 'kind': 'group', 'children': [
            {'id': 'a', 'kind': 'form', 'name': 'A', 'table_id': self.a.pk}]}])

    def save_role(self, name, tables=None, groups=None, codes=None):
        response = self.client.post('/api/pipecloud/accounts/roles/', {'name': name,
            'permissions': codes or ['project.view', 'form.view'], 'applications': [
                {'projectId': self.project.pk, 'allForms': False, 'groups': groups or [], 'tables': tables or []}]}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        return AccessRole.objects.get(name=name)

    def test_registration_has_default_role_but_no_business_access(self):
        self.client.logout()
        response = self.client.post('/api/pipecloud/accounts/register/', {'username': 'new_member',
            'password': 'Test-password-39481', 'passwordConfirm': 'Test-password-39481', 'admin': True}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        user = get_user_model().objects.get(username='new_member')
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)
        self.assertEqual(self.client.get('/api/pipecloud/projects/').json()['rows'], [])
        self.client.force_login(self.admin)
        data = self.client.get('/api/pipecloud/accounts/roles/').json()
        default = next(role for role in data['roles'] if role.get('default'))
        response = self.client.post('/api/pipecloud/accounts/roles/', {**default,
            'permissions': ['project.view', 'form.view'], 'applications': [{'projectId': self.project.pk,
                'allForms': False, 'groups': ['group'], 'tables': []}]}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.client.force_login(user)
        self.assertEqual([item['id'] for item in self.client.get('/api/pipecloud/projects/').json()['rows']], [self.project.pk])
        catalog = self.client.get(f'/api/pipecloud/business-tables/?project_id={self.project.pk}')
        self.assertEqual(catalog.status_code, 200, catalog.content)
        self.assertEqual([item['id'] for item in catalog.json()['tables']], [self.a.pk])

    def test_roles_do_not_combine_edit_behavior_with_another_roles_scope(self):
        from platform_core.data_access import authorize
        from django.core.exceptions import PermissionDenied
        editor = self.save_role('A editor', tables=[self.a.pk], codes=['project.view', 'form.view', 'form.record.edit'])
        viewer = self.save_role('B viewer', tables=[self.b.pk])
        user = get_user_model().objects.create_user('scoped_member')
        for role in (editor, viewer): UserProjectRole.objects.create(user=user, project=self.project, role=role)
        authorize(self.project, user, self.a, 'update')
        authorize(self.project, user, self.b, 'read')
        with self.assertRaises(PermissionDenied): authorize(self.project, user, self.b, 'update')
        self.client.force_login(user)
        response = self.client.patch(f'/api/pipecloud/projects/{self.project.pk}/application/',
            {'revision': 1, 'nodes': []}, content_type='application/json')
        self.assertEqual(response.status_code, 403)

    def test_invalid_scope_is_atomic_and_legacy_memberships_remain_valid(self):
        response = self.client.post('/api/pipecloud/accounts/roles/', {'name': 'bad_scope',
            'permissions': ['project.view'], 'applications': [{'projectId': self.project.pk, 'allForms': False,
            'groups': ['missing'], 'tables': []}]}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(AccessRole.objects.filter(name='bad_scope').exists())
        role = AccessRole.objects.create(name='legacy', permissions=['project.view', 'form.view'])
        user = get_user_model().objects.create_user('legacy')
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        from platform_core.data_access import authorize
        authorize(self.project, user, self.b)

    def test_metadata_and_design_endpoints_enforce_scope(self):
        role = self.save_role('Only A', tables=[self.a.pk], codes=['project.view', 'form.view', 'form.design'])
        user = get_user_model().objects.create_user('scope_reader')
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        self.client.force_login(user)
        for route in [f'platform/forms/{self.b.pk}/sharing/', f'platform/data/tables/{self.b.pk}/behavior/',
                      f'platform/data/tables/{self.b.pk}/capabilities/']:
            response = self.client.get(f'/api/pipecloud/{route}?project_id={self.project.pk}')
            self.assertEqual(response.status_code, 403, (route, response.content))

    def test_revoking_role_application_also_revokes_legacy_assignments(self):
        role = self.save_role('Restricted', tables=[self.a.pk])
        user = get_user_model().objects.create_user('revoked_member')
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        response = self.client.post('/api/pipecloud/accounts/roles/', {'id': role.pk, 'name': role.name,
            'permissions': role.permissions, 'applications': []}, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.client.force_login(user)
        self.assertEqual(self.client.get('/api/pipecloud/projects/').json()['rows'], [])

    def test_repeated_initialization_keeps_default_registration_role_ungranted(self):
        from io import StringIO
        from django.core.management import call_command
        from .models import RegistrationPolicy, RoleApplicationAccess
        from .role_access import default_role
        role = default_role()
        call_command('init_erp', stdout=StringIO())
        first = list(Project.objects.values_list('pk', 'project_name'))
        call_command('init_erp', stdout=StringIO())
        self.assertEqual(list(Project.objects.values_list('pk', 'project_name')), first)
        self.assertEqual(RegistrationPolicy.objects.get(pk=1).default_role_id, role.pk)
        self.assertFalse(RoleApplicationAccess.objects.filter(role=role).exists())
