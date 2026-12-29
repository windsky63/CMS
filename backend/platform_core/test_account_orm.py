from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import AccessRole, ApplicationMenu, BusinessTable, Project, UserProjectRole
from .models import FormShare


class AccountQueryTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('account_orm', '', 'test-password')
        self.user = get_user_model().objects.create_user('assigned_user')
        self.client.force_login(self.admin)
        self.project = Project.objects.create(project_name='First')
        self.role = AccessRole.objects.create(name='Member', permissions=['project.view'])

    def test_role_management_catalog_batches_application_menus_and_form_scopes(self):
        ApplicationMenu.objects.create(project=self.project, nodes=[{'id': 'first', 'kind': 'group', 'name': 'First', 'children': []}])
        first = BusinessTable.objects.create(project=self.project, name='Owned', fields=[])
        self.assertEqual(self.client.get('/api/pipecloud/accounts/roles/').status_code, 200)
        with CaptureQueriesContext(connection) as small:
            response = self.client.get('/api/pipecloud/accounts/roles/')
            self.assertEqual(response.status_code, 200)
        projects = [Project.objects.create(project_name=f'Project {index}') for index in range(12)]
        shared = BusinessTable.objects.create(project=projects[0], name='Shared', fields=[])
        FormShare.objects.create(table=shared, project=self.project, mode='read', actor=self.admin)
        hidden = BusinessTable.objects.create(project=projects[1], name='Unshared', fields=[])
        with CaptureQueriesContext(connection) as large:
            response = self.client.get('/api/pipecloud/accounts/roles/')
            self.assertEqual(response.status_code, 200)
        applications = {item['id']: item for item in response.json()['applications']}
        self.assertEqual({item['id'] for item in applications[self.project.pk]['tables']}, {first.pk, shared.pk})
        self.assertNotIn(hidden.pk, {item['id'] for item in applications[self.project.pk]['tables']})
        self.assertEqual(applications[self.project.pk]['nodes'][0]['id'], 'first')
        self.assertEqual(applications[projects[-1].pk]['nodes'], [])
        self.assertLessEqual(len(large), len(small) + 1)

    def test_assignment_validation_batches_projects_and_roles(self):
        def save(projects):
            return self.client.post('/api/pipecloud/accounts/users/', {'id': self.user.pk, 'assignments': [
                {'projectId': project.pk, 'roleId': self.role.pk} for project in projects]}, content_type='application/json')
        # Initialize the preset outside the measured requests.
        self.assertEqual(save([self.project]).status_code, 200)
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(save([self.project]).status_code, 200)
        projects = [self.project, *(Project.objects.create(project_name=f'Assign {index}') for index in range(11))]
        with CaptureQueriesContext(connection) as large:
            self.assertEqual(save(projects).status_code, 200)
        self.assertEqual(UserProjectRole.objects.filter(user=self.user).count(), 12)
        self.assertLessEqual(len(large), len(small) + 1)

    def test_invalid_or_duplicate_assignments_roll_back_account_changes(self):
        UserProjectRole.objects.create(user=self.user, project=self.project, role=self.role)
        valid = {'projectId': self.project.pk, 'roleId': self.role.pk}
        for invalid in [[valid, valid], [valid, {'projectId': self.project.pk + 999, 'roleId': self.role.pk}],
                        [valid, {'projectId': self.project.pk, 'roleId': self.role.pk + 999}]]:
            with self.subTest(assignments=invalid):
                response = self.client.post('/api/pipecloud/accounts/users/', {
                    'id': self.user.pk, 'active': False, 'assignments': invalid}, content_type='application/json')
                self.assertEqual(response.status_code, 400)
                self.user.refresh_from_db()
                self.assertTrue(self.user.is_active)
                self.assertEqual(list(UserProjectRole.objects.filter(user=self.user).values_list('project_id', 'role_id')),
                                 [(self.project.pk, self.role.pk)])
