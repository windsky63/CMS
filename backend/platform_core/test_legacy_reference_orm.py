from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from pipecloud.models import AccessRole, BusinessTable, BusinessTableKey, BusinessTableRow, Project, UserProjectRole
from .models import FormShare


class LegacyReferenceQueryTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('legacy_reference', '', 'test-password')
        self.project = Project.objects.create(project_name='References')
        self.target = BusinessTable.objects.create(project=self.project, name='Target', fields=[
            {'key': 'code', 'label': 'Code', 'type': 'text', 'unique': True},
            {'key': 'description', 'label': 'Description', 'type': 'text'}])
        self.source = BusinessTable.objects.create(project=self.project, name='Source', fields=[])
        self.row = BusinessTableRow.all_objects.create(table=self.source, values={})
        self.client.force_login(self.admin)

    def target_row(self, code):
        row = BusinessTableRow.all_objects.create(table=self.target, values={'code': code, 'description': f'Target {code}'})
        BusinessTableKey.objects.create(table=self.target, row=row, field='code', value=code)
        return row

    def source_references(self, values):
        self.source.fields = [{'key': f'ref_{index}', 'label': f'Reference {index}', 'type': 'text',
                               'reference': {'table': f'custom:{self.target.pk}', 'field': 'code'}} for index in range(len(values))]
        self.source.save(update_fields=['fields'])
        self.row.values = {f'ref_{index}': value for index, value in enumerate(values)}
        self.row.save(update_fields=['values'])

    def get(self):
        return self.client.get(f'/api/pipecloud/business-tables/{self.source.pk}/rows/{self.row.pk}/links/?project_id={self.project.pk}')

    def test_same_target_references_are_read_in_one_batch_with_legacy_values(self):
        for index in range(13): self.target_row(f'CODE-{index}')
        self.source_references(['CODE-0'])
        with CaptureQueriesContext(connection) as small:
            self.assertEqual(self.get().status_code, 200)
        self.source_references([f'CODE-{index}' for index in range(13)])
        with CaptureQueriesContext(connection) as large:
            response = self.get()
        self.assertEqual(response.status_code, 200)
        links = response.json()['links']
        self.assertEqual(len(links), 13)
        self.assertEqual(links[12], {'field': 'Reference 12', 'table': 'Target', 'key': 'CODE-12',
                                     'values': {'Code': 'CODE-12', 'Description': 'Target CODE-12'}})
        self.assertLessEqual(len(large), len(small) + 1)

    def test_database_comparison_and_missing_reference_errors_are_preserved(self):
        self.target_row('UPPER')
        self.source_references(['upper', 'MISSING'])
        response = self.get()
        self.assertEqual(response.status_code, 200)
        links = response.json()['links']
        self.assertEqual(links[0]['values']['Code'], 'UPPER')
        self.assertEqual(links[1], {'field': 'Reference 1', 'key': 'MISSING', 'error': '“Target”中找不到关联键 MISSING'})

    def test_shared_reference_access_is_checked_again_after_revocation(self):
        owner = Project.objects.create(project_name='Owner')
        self.target.project = owner; self.target.save(update_fields=['project'])
        self.target_row('SHARED')
        self.source_references(['SHARED'])
        viewer = get_user_model().objects.create_user('legacy_viewer')
        role = AccessRole.objects.create(name='Legacy viewer', permissions=['project.view', 'form.view'])
        UserProjectRole.objects.create(user=viewer, project=self.project, role=role)
        self.client.force_login(viewer)
        self.assertIn('error', self.get().json()['links'][0])
        share = FormShare.objects.create(table=self.target, project=self.project, mode='read', actor=self.admin)
        self.assertEqual(self.get().json()['links'][0]['values']['Code'], 'SHARED')
        share.mode = 'none'; share.save(update_fields=['mode'])
        self.assertIn('error', self.get().json()['links'][0])

    def test_builtin_reference_values_missing_and_ambiguous_keys_keep_legacy_output(self):
        AccessRole.objects.create(name='BUILTIN-A', permissions=['project.view'])
        AccessRole.objects.create(name='BUILTIN-B', permissions=[])
        self.source.fields = [
            {'key': 'found', 'label': 'Found', 'reference': {'table': 'roles', 'field': 'name'}},
            {'key': 'missing', 'label': 'Missing', 'reference': {'table': 'roles', 'field': 'name'}},
            {'key': 'ambiguous', 'label': 'Ambiguous', 'reference': {'table': 'role_flags', 'field': 'builtin'}}]
        self.source.save(update_fields=['fields'])
        self.row.values = {'found': 'BUILTIN-A', 'missing': 'BUILTIN-MISSING', 'ambiguous': False}
        self.row.save(update_fields=['values'])
        query = AccessRole.objects.filter(name__startswith='BUILTIN-')
        with patch('pipecloud.services.business_tables.builtin_tables', return_value={
                'roles': ('Roles', query, 'name', AccessRole), 'role_flags': ('Flags', query, 'builtin', AccessRole)}):
            response = self.get()
        self.assertEqual(response.status_code, 200)
        links = response.json()['links']
        self.assertEqual(links[0], {'field': 'Found', 'table': 'Roles', 'key': 'BUILTIN-A',
                                    'values': {'name': 'BUILTIN-A', 'permissions': ['project.view'], 'builtin': False}})
        self.assertEqual(links[1]['error'], '“Roles”中关联键 BUILTIN-MISSING不存在或不唯一')
        self.assertEqual(links[2]['error'], '“Flags”中关联键 False不存在或不唯一')
