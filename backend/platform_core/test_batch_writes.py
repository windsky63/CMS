from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from pipecloud.models import Project, BusinessTable, BusinessTableRow, BusinessTableKey, BusinessTableLink
from pipecloud.services import business_tables as forms, business_table_storage as storage
from . import events, record_rules
from .models import Event, RecordRevision, RecordMetadata, FormBehavior, Delivery
from .record_context import mutation
from .registry import Plugin
from .write_preparation import prepared_tables


class BatchWriteTests(TransactionTestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_superuser('batch_owner')
        self.project = Project.objects.create(project_name='Batch writes')
        self.table = forms.save_definition(self.project, {'name': 'Items', 'fields': [
            {'key': 'code', 'label': 'Code', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'quantity', 'label': 'Quantity', 'type': 'number'},
            {'key': 'total', 'label': 'Total', 'type': 'number'},
        ]})

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def create(self, values, table=None):
        self.assertTrue(hasattr(forms, 'create_rows'), 'Public batch creation is missing')
        table = table or self.table
        with mutation(self.actor, self.project, source='batch.test'):
            return forms.create_rows(self.project, table.pk, [
                {'schemaRevision': table.revision, 'values': item} for item in values
            ])

    def test_bulk_creation_preserves_formulas_mirrors_and_audit_snapshots(self):
        FormBehavior.objects.create(table=self.table, formulas={'total': 'quantity * 2'})
        rows = self.create([{'code': 'A', 'quantity': '2'}, {'code': 'B', 'quantity': '3'}])
        self.assertEqual([row.values['total'] for row in rows], ['4', '6'])
        self.assertTrue(all(row.pk and row._platform_revision_id for row in rows))
        self.assertEqual(storage.table_model(self.table).objects.count(), 2)
        self.assertEqual(RecordMetadata.objects.count(), 2)
        revisions = list(RecordRevision.objects.order_by('id'))
        self.assertEqual([item.current['values']['total'] for item in revisions], ['4', '6'])
        self.assertEqual({item.actor_id for item in revisions}, {self.actor.pk})
        self.assertEqual({item.source for item in revisions}, {'batch.test'})
        self.assertEqual(Event.objects.filter(name='record.created').count(), 2)

    def test_duplicate_keys_rollback_all_bulk_side_effects_and_allow_retry(self):
        with self.assertRaises(forms.TableError):
            self.create([{'code': 'same'}, {'code': 'same'}])
        self.assertFalse(BusinessTableRow.all_objects.exists())
        self.assertFalse(BusinessTableKey.objects.exists())
        self.assertFalse(storage.table_model(self.table).objects.exists())
        self.assertFalse(RecordRevision.objects.exists())
        self.assertFalse(RecordMetadata.objects.exists())
        self.assertFalse(Event.objects.exists())
        self.assertEqual(len(self.create([{'code': 'same'}])), 1)

    def test_references_keep_database_collation_and_reject_missing_targets(self):
        self.create([{'code': 'Target'}])
        child = forms.save_definition(self.project, {'name': 'Child', 'fields': [
            {'key': 'code', 'label': 'Code', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'parent', 'label': 'Parent', 'type': 'text',
             'reference': {'table': f'custom:{self.table.pk}', 'field': 'code'}},
        ]})
        rows = self.create([{'code': 'C1', 'parent': 'target'}, {'code': 'C2', 'parent': 'Target'}], child)
        self.assertEqual(BusinessTableLink.objects.filter(source__in=rows).count(), 2)
        with self.assertRaises(forms.TableError):
            self.create([{'code': 'C3', 'parent': 'missing'}], child)
        self.assertEqual(child.rows.count(), 2)

    def test_viewer_cannot_use_bulk_creation(self):
        self.actor = get_user_model().objects.create_user('batch_outsider')
        with self.assertRaises(PermissionDenied):
            self.create([{'code': 'DENIED'}])
        self.assertFalse(self.table.rows.exists())

    def test_unmarked_hook_keeps_sequential_visibility_and_rolls_back(self):
        def validate(context, table, values, previous, row, operation):
            if table.rows.exists():
                raise ValidationError('Only one record is allowed')
        plugin = Plugin('example', record_hooks=('plugins.example.validate',))
        with patch('platform_core.record_rules.installed', return_value=(plugin,)), \
                patch('platform_core.record_rules.import_string', return_value=validate):
            with self.assertRaises(ValidationError):
                self.create([{'code': 'A'}, {'code': 'B'}])
        self.assertFalse(self.table.rows.exists())

    def test_locked_rule_snapshot_is_reused_and_cleared_after_exception(self):
        with self.assertRaises(RuntimeError):
            with prepared_tables(self.project, [self.table.pk]) as tables:
                with CaptureQueriesContext(connection) as queries:
                    for _ in range(10):
                        self.assertIsNone(record_rules.behavior(tables[self.table.pk]))
                reads = [item for item in queries if 'erp_platform_formbehavior' in item['sql']]
                self.assertLessEqual(len(reads), 1)
                raise RuntimeError('Abort snapshot')
        config = FormBehavior.objects.create(table=self.table, formulas={'total': 'quantity * 3'})
        self.assertEqual(record_rules.behavior(self.table).pk, config.pk)

    def test_event_without_subscribers_is_durable_without_commit_callback(self):
        with transaction.atomic():
            before = len(connection.run_on_commit)
            pk = events.publish('batch.no_subscribers', value=1)
            self.assertTrue(Event.objects.filter(pk=pk).exists())
            self.assertEqual(len(connection.run_on_commit), before)

    def test_batch_events_with_subscriber_deliver_only_after_commit(self):
        self.assertTrue(hasattr(events, 'publish_many'), 'Batch event publishing is missing')
        calls = []
        with patch.dict(events._handlers, {'batch.subscribed': {'receiver': lambda **p: calls.append(p['value'])}}):
            with transaction.atomic():
                events.publish_many('batch.subscribed', [{'value': 1}, {'value': 2}])
                self.assertEqual(calls, [])
                self.assertEqual(Delivery.objects.count(), 2)
            self.assertEqual(calls, [1, 2])
        self.assertEqual(Delivery.objects.filter(status='done').count(), 2)

    def test_late_mirror_failure_rolls_back_records_keys_and_outbox(self):
        original = storage.create_rows
        def fail(table, rows):
            original(table, rows)
            raise RuntimeError('Mirror write failed')
        with patch.object(storage, 'create_rows', fail), self.assertRaises(RuntimeError):
            self.create([{'code': 'A'}, {'code': 'B'}])
        self.assertFalse(self.table.rows.exists())
        self.assertFalse(storage.table_model(self.table).objects.exists())
        self.assertFalse(BusinessTableKey.objects.exists())
        self.assertFalse(RecordRevision.objects.exists())
        self.assertFalse(Event.objects.exists())

    def test_existing_database_collation_conflicts_and_stale_schema_are_rejected(self):
        self.create([{'code': 'Existing'}])
        with self.assertRaises(forms.TableError):
            self.create([{'code': 'Fresh'}, {'code': 'existing'}])
        self.assertEqual(self.table.rows.count(), 1)
        with mutation(self.actor, self.project), self.assertRaises(forms.TableError):
            forms.create_rows(self.project, self.table.pk, [{'schemaRevision': 0, 'values': {'code': 'Stale'}}])
        self.assertEqual(self.table.rows.count(), 1)

    def test_bulk_create_respects_business_rules_and_batch_limit(self):
        FormBehavior.objects.create(table=self.table,
            rules=[{'field': 'quantity', 'op': 'gte', 'value': 0, 'message': 'Positive only'}])
        with self.assertRaises(ValidationError):
            self.create([{'code': 'A', 'quantity': '2'}, {'code': 'B', 'quantity': '-1'}])
        self.assertFalse(self.table.rows.exists())
        with self.assertRaises(forms.TableError):
            self.create([{'code': str(index)} for index in range(501)])

    def test_bulk_creation_uses_bounded_database_round_trips(self):
        with CaptureQueriesContext(connection) as queries:
            self.create([{'code': str(index)} for index in range(100)])
        self.assertEqual(self.table.rows.count(), 100)
        self.assertLess(len(queries), 250)
