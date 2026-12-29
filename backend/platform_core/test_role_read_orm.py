from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import AccessRole, ApplicationMenu, BusinessTable, Project, UserProjectRole
from pipecloud.services.rbac import permissions_by_project
from .applications import application_catalog
from .context import Context
from .file_listing import page_policy
from .models import AccountRole, RoleApplicationAccess, RoleScopePolicy, StoredFile
from .role_access import allowed_codes, grants, visible_ids


class RoleReadQueryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('role_read_orm')
        self.project = Project.objects.create(project_name='First')

    def global_role(self, name, *, all_applications=False):
        role = AccessRole.objects.create(name=name, permissions=['project.view', 'project.delete', 'form.view', 'form.record.edit', 'files.delete'])
        AccountRole.objects.create(user=self.user, role=role)
        RoleScopePolicy.objects.create(role=role, all_applications=all_applications)
        return role

    def test_non_admin_application_catalog_has_bounded_authorization_reads(self):
        self.global_role('All applications', all_applications=True)
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(len(application_catalog(self.user)), 1)
        Project.objects.bulk_create([Project(project_name=f'Project {index}') for index in range(12)])
        with CaptureQueriesContext(connection) as large:
            result = application_catalog(self.user)
        self.assertEqual(len(result), 13)
        self.assertTrue(all('project.delete' in item['permissions'] for item in result))
        self.assertLessEqual(len(large), len(small) + 1)

    def test_all_application_roles_read_project_ids_once(self):
        self.global_role('All first', all_applications=True)
        with CaptureQueriesContext(connection) as small:
            self.assertIn(self.project.pk, permissions_by_project(self.user))
        for index in range(8): self.global_role(f'All extra {index}', all_applications=True)
        with CaptureQueriesContext(connection) as large:
            self.assertIn(self.project.pk, permissions_by_project(self.user))
        self.assertLessEqual(len(large), len(small) + 1)

    def test_visible_forms_share_one_menu_read_across_group_roles(self):
        table = BusinessTable.objects.create(project=self.project, name='Visible', fields=[])
        ApplicationMenu.objects.create(project=self.project, nodes=[
            {'id': 'group', 'kind': 'group', 'children': [{'id': 'form', 'kind': 'form', 'table_id': table.pk}]}])
        first = self.global_role('Group first')
        RoleApplicationAccess.objects.create(role=first, project=self.project, groups=['group'])
        tables = BusinessTable.objects.filter(project=self.project)
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(set(visible_ids(self.user, self.project, tables)), {table.pk})
        for index in range(8):
            role = self.global_role(f'Group extra {index}')
            RoleApplicationAccess.objects.create(role=role, project=self.project, groups=['group'])
        with CaptureQueriesContext(connection) as large:
            self.assertEqual(set(visible_ids(self.user, self.project, tables)), {table.pk})
        self.assertLessEqual(len(large), len(small) + 1)

    def test_group_cache_does_not_mix_applications_with_the_same_group_id(self):
        other = Project.objects.create(project_name='Other')
        first = BusinessTable.objects.create(project=self.project, name='First form', fields=[])
        second = BusinessTable.objects.create(project=other, name='Other form', fields=[])
        role = self.global_role('Two scopes')
        for project, table in [(self.project, first), (other, second)]:
            RoleApplicationAccess.objects.create(role=role, project=project, groups=['same'])
            ApplicationMenu.objects.create(project=project, nodes=[{'id': 'same', 'kind': 'group', 'children': [
                {'id': f'form-{table.pk}', 'kind': 'form', 'table_id': table.pk}]}])
        cache = {}
        first_snapshot = grants(self.user, self.project)
        second_snapshot = grants(self.user, other)
        self.assertEqual(allowed_codes(self.user, self.project, {'form.view'}, first, snapshot=first_snapshot, group_cache=cache), {'form.view'})
        self.assertEqual(allowed_codes(self.user, other, {'form.view'}, second, snapshot=second_snapshot, group_cache=cache), {'form.view'})
        self.assertEqual(allowed_codes(self.user, other, {'form.view'}, first, snapshot=second_snapshot, group_cache=cache), set())

    def test_catalog_reflects_revocation_and_scopes_from_each_application(self):
        other = Project.objects.create(project_name='Other')
        role = self.global_role('Scoped')
        scope = RoleApplicationAccess.objects.create(role=role, project=self.project, all_forms=True)
        RoleApplicationAccess.objects.create(role=role, project=other, all_forms=False)
        before = {item['id']: item for item in application_catalog(self.user)}
        self.assertIn('project.delete', before[self.project.pk]['permissions'])
        self.assertNotIn('project.delete', before[other.pk]['permissions'])
        scope.delete()
        after = {item['id']: item for item in application_catalog(self.user)}
        self.assertNotIn(self.project.pk, after)
        self.assertIn(other.pk, after)

    def test_file_page_authorization_does_not_repeat_queries_for_distinct_tables(self):
        role = self.global_role('Files')
        scope = RoleApplicationAccess.objects.create(role=role, project=self.project, all_forms=True)
        def make_file(index):
            table = BusinessTable.objects.create(project=self.project, name=f'Table {index}', fields=[])
            return StoredFile.objects.create(project=self.project, table=table, name=f'{index}.txt')
        first = make_file(0)
        ctx = Context(self.user, self.project)
        with CaptureQueriesContext(connection) as small:
            policy = page_policy(ctx, [first])
            self.assertTrue(policy(first)['can_replace'])
        items = [first, *(make_file(index) for index in range(1, 13))]
        with CaptureQueriesContext(connection) as large:
            policy = page_policy(ctx, items)
            self.assertTrue(all(policy(item)['can_replace'] for item in items))
        self.assertLessEqual(len(large), len(small) + 1)
        scope.all_forms = False; scope.tables = [first.table_id]; scope.save(update_fields=['all_forms', 'tables'])
        policy = page_policy(ctx, items)
        self.assertTrue(policy(first)['can_replace'])
        self.assertFalse(policy(items[-1])['can_replace'])
