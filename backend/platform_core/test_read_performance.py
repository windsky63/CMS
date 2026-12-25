from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from pipecloud.models import AccessRole
from . import data, test_data as fixtures
from .models import RoleScopePolicy, RoleApplicationAccess
from .permissions import BASE_PERMISSIONS


class ReadPerformanceTests(TransactionTestCase):
    setUp = fixtures.CommonDataTests.setUp
    def tearDown(self):
        from pipecloud.models import BusinessTable
        from pipecloud.services import business_table_storage
        for table in BusinessTable.objects.all(): business_table_storage.drop_table(table)
        super().tearDown()

    def test_description_permission_queries_do_not_grow_per_code(self):
        role=AccessRole.objects.get(name=self.editor.username)
        RoleScopePolicy.objects.create(role=role)
        RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[self.table.pk])
        role.permissions=['project.view','form.view'];role.save()
        with CaptureQueriesContext(connection) as small: data.describe(self.ctx,self.table)
        role.permissions=list(BASE_PERMISSIONS);role.save()
        with CaptureQueriesContext(connection) as large: payload=data.describe(self.ctx,self.table)
        print(f'PERF describe permissions: small={len(small)}, many={len(large)}')
        self.assertIn('form.view',payload['permissions'])
        self.assertLessEqual(len(large),len(small)+3)

    def test_unfiltered_page_counts_its_row_range_only_once(self):
        with CaptureQueriesContext(connection) as queries: result=data.query(self.adminctx,self.table.pk)
        counts=[item['sql'] for item in queries if 'COUNT(' in item['sql'].upper() and 'pipecloud_businesstablerow' in item['sql']]
        print(f'PERF page row COUNTs: {len(counts)}')
        self.assertEqual(result['total'],result['table']['rowCount'])
        self.assertEqual(len(counts),1)

    def test_filtered_total_does_not_replace_unfiltered_row_count(self):
        for code in ('A','B'):
            data.write(self.adminctx,self.table.pk,{'schemaRevision':self.table.revision,'values':{'code':code}})
        result=data.query(self.adminctx,self.table.pk,{'filter':{'field':'code','op':'eq','value':'A'}})
        self.assertEqual(result['total'],1)
        self.assertEqual(result['table']['rowCount'],2)

    def test_role_listing_uses_bounded_bulk_queries(self):
        from .preset_roles import ensure
        from .role_access import default_role,role_payload
        ensure();default_role()
        with CaptureQueriesContext(connection) as baseline: role_payload()
        for index in range(20):
            role=AccessRole.objects.create(name=f'Perf role {index}',permissions=['form.view'])
            RoleScopePolicy.objects.create(role=role)
            RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[self.table.pk])
        with CaptureQueriesContext(connection) as queries: result=role_payload()
        print(f'PERF role listing: {len(result)} roles, {len(queries)} SQL queries')
        self.assertEqual(len(queries),len(baseline))
        self.assertEqual(len([item for item in result if item['name'].startswith('Perf role')]),20)
