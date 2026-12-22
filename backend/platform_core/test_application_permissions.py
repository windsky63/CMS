from django.contrib.auth import get_user_model
from django.test import TestCase

from pipecloud.models import AccessRole, Project, UserProjectRole


class ApplicationPermissionTests(TestCase):
    def setUp(self):
        self.member = get_user_model().objects.create_user('application_editor')
        self.project = Project.objects.create(project_name='人工业务应用')
        self.other = Project.objects.create(project_name='其他应用')
        self.role = AccessRole.objects.create(name='应用资料编辑者', permissions=['project.view', 'project.edit'])
        UserProjectRole.objects.create(user=self.member, project=self.project, role=self.role)
        self.client.force_login(self.member)

    def test_application_edit_permission_also_applies_to_plain_applications(self):
        response = self.client.patch(f'/api/pipecloud/projects/{self.project.pk}/',
                                     {'name': '编辑后的人工应用'}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_name, '编辑后的人工应用')

    def test_permissions_are_scoped_and_readonly_members_cannot_edit(self):
        response = self.client.patch(f'/api/pipecloud/projects/{self.other.pk}/', {'name': '越权'}, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.role.permissions = ['project.view']; self.role.save(update_fields=['permissions'])
        response = self.client.patch(f'/api/pipecloud/projects/{self.project.pk}/', {'name': '越权'}, content_type='application/json')
        self.assertEqual(response.status_code, 403)
        self.project.refresh_from_db()
        self.assertEqual(self.project.project_name, '人工业务应用')

    def test_catalog_reports_effective_permissions_and_hides_missing_view_grants(self):
        hidden = Project.objects.create(project_name='未授予查看权限')
        empty = AccessRole.objects.create(name='空角色', permissions=[])
        UserProjectRole.objects.create(user=self.member, project=hidden, role=empty)
        response = self.client.get('/api/pipecloud/projects/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['id'] for row in response.json()['rows']], [self.project.pk])
        self.assertEqual(set(response.json()['rows'][0]['permissions']), {'project.view', 'project.edit'})
