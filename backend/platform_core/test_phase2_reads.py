import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from django.db import connection,close_old_connections
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.core.exceptions import PermissionDenied,ValidationError
from pipecloud.models import BusinessTable,BusinessTableRow,AccessRole
from pipecloud.services import business_tables as forms,business_table_storage as storage
from . import data,test_data as fixtures,files
from .record_context import mutation
from .context import Context
from .models import StoredFile,FileVersion,PresetRole,RegistrationPolicy,RoleScopePolicy,RoleApplicationAccess


class BatchReadTests(TransactionTestCase):
    setUp=fixtures.CommonDataTests.setUp
    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()
    def test_catalog_queries_do_not_grow_per_form(self):
        with mutation(self.editor,self.project):
            with CaptureQueriesContext(connection) as small:forms.catalog(self.project)
        for index in range(10):forms.save_definition(self.project,{'name':f'Form {index}','fields':[self.table.fields[0]]})
        with mutation(self.editor,self.project):
            with CaptureQueriesContext(connection) as large:result=forms.catalog(self.project)
        print(f'PHASE2 catalog SQL: 1 form={len(small)}, 11 forms={len(large)}')
        self.assertEqual(len(result['tables']),11);self.assertLessEqual(len(large),len(small)+1)
    def test_reference_expansion_is_bounded_by_target_not_row_count(self):
        target=data.write(self.adminctx,self.table.pk,{'schemaRevision':1,'values':{'code':'TARGET'}})
        source=forms.save_definition(self.project,{'name':'References','fields':[self.table.fields[0],{'key':'target','label':'Target','type':'text','reference':{'table':forms.custom_key(self.table),'field':'code'}}]})
        BusinessTableRow.objects.bulk_create([BusinessTableRow(table=source,values={'code':str(i),'target':'TARGET'}) for i in range(500)],batch_size=500)
        spec={'expand':[{'field':'target','fields':['code']}],'page_size':50}
        with CaptureQueriesContext(connection) as small:data.query(self.ctx,source.pk,spec)
        with CaptureQueriesContext(connection) as large:result=data.query(self.ctx,source.pk,{**spec,'page_size':500})
        self.assertEqual(len(result['rows']),500);self.assertEqual(result['rows'][0]['references']['target']['id'],target['id'])
        print(f'PHASE2 reference SQL: 50 rows={len(small)}, 500 rows={len(large)}')
        self.assertLessEqual(len(large),len(small)+1)
        role=AccessRole.objects.get(name=self.editor.username);RoleScopePolicy.objects.create(role=role);RoleApplicationAccess.objects.create(role=role,project=self.project,tables=[source.pk])
        with self.assertRaises(PermissionDenied):data.query(self.ctx,source.pk,spec)
    def test_file_listing_queries_do_not_grow_per_file(self):
        role=AccessRole.objects.get(name=self.editor.username);role.permissions+=['project.edit','files.delete'];role.save()
        def add(index):
            item=StoredFile.objects.create(project=self.project,name=f'{index}.txt')
            FileVersion.objects.create(file=item,number=1,storage_key=f'not-materialized-{index}',size=10,sha256='0'*64,name=item.name,content_type='text/plain')
        add(0);ctx=Context(self.editor,self.project)
        with CaptureQueriesContext(connection) as small:files.listing(ctx)
        for index in range(1,50):add(index)
        with CaptureQueriesContext(connection) as large:result=files.listing(ctx)
        print(f'PHASE2 file SQL: 1 file={len(small)}, 50 files={len(large)}')
        self.assertEqual(len(result['files']),50);self.assertTrue(result['files'][0]['capabilities']['can_delete'])
        self.assertLessEqual(len(large),len(small)+1)
    def test_cursor_has_no_count_and_is_bound_to_actor_and_schema(self):
        BusinessTableRow.objects.bulk_create([BusinessTableRow(table=self.table,values={'code':str(i)}) for i in range(120)])
        with CaptureQueriesContext(connection) as queries:result=data.query(self.adminctx,self.table.pk,{'cursor':'start','page_size':50})
        self.assertTrue(result['has_more']);self.assertIsNone(result['total'])
        self.assertFalse(any('COUNT(' in query['sql'].upper() for query in queries))
        second=data.query(self.adminctx,self.table.pk,{'cursor':result['next_cursor'],'page_size':50})
        self.assertGreater(second['rows'][0]['id'],result['rows'][-1]['id'])
        with self.assertRaises(ValidationError):data.query(self.ctx,self.table.pk,{'cursor':result['next_cursor'],'page_size':50})
    def test_indexed_typed_filters_sort_and_explain_use_physical_column(self):
        table=forms.save_definition(self.project,{'name':'Indexed','fields':[self.table.fields[0],{'key':'amount','label':'Amount','type':'integer','query_index':True}]})
        rows=BusinessTableRow.objects.bulk_create([BusinessTableRow(table=table,values={'code':str(i),'amount':i}) for i in range(2000)],batch_size=500)
        rows=list(BusinessTableRow.objects.filter(table=table).order_by('pk'))
        model=storage.table_model(table);model.objects.bulk_create([model(pk=row.pk,code=row.values['code'],amount=row.values['amount']) for row in rows],batch_size=500)
        spec={'filter':{'field':'amount','op':'eq','value':1999},'sort':[{'field':'amount','direction':'desc'}]}
        result=data.query(self.adminctx,table.pk,spec);self.assertEqual(result['rows'][0]['values']['amount'],1999)
        from .query_language import compile_filter
        query=compile_filter(BusinessTableRow.objects.filter(table=table),table,spec['filter'])
        explain=json.loads(query.explain(format='JSON'));text=json.dumps(explain)
        self.assertIn('amount',text);self.assertIn('used_key_parts',text)
        self.assertNotIn('JSON_EXTRACT',str(query.query));print('PHASE2 indexed query uses native column and index')

    def test_index_upgrade_nulls_decimal_dates_aggregation_and_removal(self):
        from decimal import Decimal
        table=forms.save_definition(self.project,{'name':'Typed upgrade','fields':[self.table.fields[0],
            {'key':'amount','label':'Amount','type':'money'},
            {'key':'day','label':'Day','type':'date'},
            {'key':'instant','label':'Instant','type':'datetime'}]})
        for code,amount,day,instant in [('A','12.34','2026-12-01','2026-12-01T10:30:00+08:00'),('B','2.00','2026-12-02','2026-12-02T11:30:00+08:00'),('C',None,None,None)]:
            data.write(self.adminctx,table.pk,{'schemaRevision':table.revision,'values':{'code':code,'amount':amount,'day':day,'instant':instant}})
        specs=[{'filter':{'field':'amount','op':'isnull','value':True}},
               {'filter':{'field':'day','op':'gte','value':'2026-12-02'}},
               {'filter':{'field':'instant','op':'lt','value':'2026-12-02T00:00:00+08:00'}},
               {'filter':{'field':'amount','op':'ne','value':'2.00'}},
               {'filter':{'any':[{'field':'amount','op':'eq','value':'2.00'},{'field':'day','op':'isnull','value':True}]}},
               {'sort':[{'field':'amount','direction':'asc'}]},
               {'group_by':['day'],'metrics':[{'name':'total','op':'sum','field':'amount'}]},
               {'metrics':[{'name':'total','op':'sum','field':'amount'}]}]
        before=[data.query(self.adminctx,table.pk,spec) for spec in specs]
        definition={'id':table.pk,'name':table.name,'revision':table.revision,'fields':[{**field,**({'query_index':True} if field['key']!='code' else {})} for field in table.fields]}
        table=forms.save_definition(self.project,definition,table.pk)
        for spec,expected in zip(specs,before):
            actual=data.query(self.adminctx,table.pk,spec)
            self.assertEqual(actual.get('groups'),expected.get('groups'))
            self.assertEqual([row['id'] for row in actual.get('rows',[])],[row['id'] for row in expected.get('rows',[])])
        self.assertEqual(data.query(self.adminctx,table.pk,specs[-1])['groups'][0]['total'],Decimal('14.34'))
        definition.update(revision=table.revision,fields=[{key:value for key,value in field.items() if key!='query_index'} for field in table.fields])
        table=forms.save_definition(self.project,definition,table.pk)
        self.assertEqual(len(data.query(self.adminctx,table.pk,specs[0])['rows']),1)

    def test_cursor_rejects_changed_filters_and_schema(self):
        for index in range(3):data.write(self.adminctx,self.table.pk,{'schemaRevision':1,'values':{'code':str(index)}})
        result=data.query(self.adminctx,self.table.pk,{'cursor':'start','page_size':1})
        with self.assertRaises(ValidationError):data.query(self.adminctx,self.table.pk,{'cursor':result['next_cursor'],'page_size':1,'filter':{'field':'code','op':'eq','value':'2'}})
        BusinessTable.objects.filter(pk=self.table.pk).update(revision=2)
        with self.assertRaises(ValidationError):data.query(self.adminctx,self.table.pk,{'cursor':result['next_cursor'],'page_size':1})

    def test_import_preparation_reduces_queries_and_preserves_rollback(self):
        from unittest.mock import patch
        from django.db import transaction
        from . import imports
        from .context import Context
        plan={'table_id':self.table.pk,'schema_revision':1,'mapping':{'Code':'code'},'key':'code','mode':'error'}
        records=[(index+2,{'Code':f'IMPORT-{index}'}) for index in range(10)]
        def measure(prepared):
            with transaction.atomic():
                with CaptureQueriesContext(connection) as captured:
                    if prepared:result=imports.apply(Context(self.admin,self.project),plan,records=records)
                    else:
                        with patch('platform_core.write_preparation.prepared_table',return_value=None):result=imports.apply(Context(self.admin,self.project),plan,records=records)
                self.assertEqual(result['created'],10);self.assertEqual(result['errors'],[])
                transaction.set_rollback(True)
            self.assertFalse(self.table.rows.exists())
            self.assertFalse(storage.table_model(self.table).objects.exists())
            return len(captured)
        baseline=measure(False);prepared=measure(True)
        print(f'PHASE2 import SQL: unprepared={baseline}, prepared={prepared}')
        self.assertLess(prepared,baseline)


class InitializationConcurrencyTests(TransactionTestCase):
    def test_concurrent_first_initialization_creates_no_orphan_roles(self):
        from .preset_roles import ensure
        from .role_access import default_role
        PresetRole.objects.all().delete();RegistrationPolicy.objects.all().delete()
        before=AccessRole.objects.count()
        def concurrent(factory):
            barrier=Barrier(4)
            def run(_):
                close_old_connections()
                try:barrier.wait(timeout=10);return factory().pk
                finally:close_old_connections()
            with ThreadPoolExecutor(max_workers=4) as pool:return list(pool.map(run,range(4)))
        self.assertEqual(len(set(concurrent(ensure))),1)
        self.assertEqual(len(set(concurrent(default_role))),1)
        self.assertEqual(AccessRole.objects.count(),before+2)
