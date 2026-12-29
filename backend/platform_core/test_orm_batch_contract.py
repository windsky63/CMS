from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .data import DataContext, batch
from .models import FormBehavior, RecordRevision, Event
from .record_context import mutation
from .registry import Plugin


class UnifiedBatchContractTests(TransactionTestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_superuser('orm_owner')
        self.project = Project.objects.create(project_name='ORM contracts')
        self.context = DataContext(self.actor, self.project, 'orm.test')
        self.table = forms.save_definition(self.project, {'name': 'Items', 'fields': [
            {'key': 'code', 'label': 'Code', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'quantity', 'label': 'Quantity', 'type': 'number'},
            {'key': 'total', 'label': 'Total', 'type': 'number'},
        ]})

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def seed(self):
        with mutation(self.actor, self.project, source='seed'):
            return forms.create_rows(self.project, self.table.pk, [
                {'schemaRevision': 1, 'values': {'code': code, 'quantity': '1'}} for code in ('A', 'B')
            ])

    def update(self, records):
        self.assertTrue(hasattr(forms, 'update_rows'), 'Common bulk update is missing')
        with mutation(self.actor, self.project, source='orm.test'):
            return forms.update_rows(self.project, self.table.pk, [dict(schemaRevision=1, **item) for item in records])

    def test_public_batch_uses_bounded_round_trips_for_new_records(self):
        with CaptureQueriesContext(connection) as queries:
            result = batch(self.context, self.table.pk, {'schemaRevision': 1, 'records': [
                {'values': {'code': str(index)}} for index in range(30)
            ]})
        self.assertEqual(len(result), 30)
        self.assertLess(len(queries), 180)

    def test_bulk_update_keeps_previous_snapshots_formulas_and_physical_values(self):
        rows = self.seed()
        FormBehavior.objects.create(table=self.table, formulas={'total': 'quantity * 3'})
        saved = self.update([{'id': row.pk, 'revision': 1, 'values': {'quantity': str(i + 2)}} for i, row in enumerate(rows)])
        self.assertEqual([row.values['total'] for row in saved], ['6', '9'])
        self.assertEqual([row.revision for row in saved], [2, 2])
        self.assertEqual([str(row.total).rstrip('0').rstrip('.') for row in storage.table_model(self.table).objects.order_by('id')], ['6', '9'])
        audits = list(RecordRevision.objects.filter(action='updated').order_by('row_id_value'))
        self.assertEqual([item.previous['values']['quantity'] for item in audits], ['1', '1'])
        self.assertEqual([item.current['values']['quantity'] for item in audits], ['2', '3'])
        self.assertEqual({item.source for item in audits}, {'orm.test'})
        self.assertEqual(Event.objects.filter(name='record.updated').count(), 2)
        self.assertTrue(all(row._platform_revision_id for row in saved))

    def test_stale_second_record_rolls_back_every_update(self):
        rows = self.seed()
        with self.assertRaises(forms.TableError):
            self.update([{'id': row.pk, 'revision': revision, 'values': {'quantity': '8'}} for row, revision in zip(rows, (1, 0))])
        self.assertEqual(list(self.table.rows.order_by('id').values_list('revision', flat=True)), [1, 1])
        self.assertEqual(RecordRevision.objects.count(), 2)
        self.assertFalse(Event.objects.filter(name='record.updated').exists())

    def test_locked_states_and_unique_changes_are_not_bypassed(self):
        rows = self.seed()
        config = FormBehavior.objects.create(table=self.table, locked_states=['draft'])
        with self.assertRaises(ValidationError):
            self.update([{'id': rows[0].pk, 'revision': 1, 'values': {'quantity': '8'}}])
        config.delete()
        with self.assertRaises(forms.TableError):
            self.update([{'id': rows[0].pk, 'revision': 1, 'values': {'code': 'B'}}])
        self.assertEqual(self.table.rows.get(pk=rows[0].pk).values['code'], 'A')

    def test_unmarked_hook_can_change_rules_for_later_records(self):
        rows = self.seed()
        config = FormBehavior.objects.create(table=self.table, formulas={'total': 'quantity * 2'})
        def validate(context, table, values, previous, row, operation):
            if values['code'] == 'A':
                FormBehavior.objects.filter(pk=config.pk).update(formulas={'total': 'quantity * 3'})
        plugin = Plugin('example', record_hooks=('plugins.example.validate',))
        with patch('platform_core.record_rules.installed', return_value=(plugin,)), patch('platform_core.record_rules.import_string', return_value=validate):
            saved = self.update([{'id': row.pk, 'revision': 1, 'values': {'quantity': '1'}} for row in rows])
        self.assertEqual([row.values['total'] for row in saved], ['2', '3'])

    def test_mixed_batch_preserves_input_order_and_partial_updates(self):
        rows = self.seed()
        result = batch(self.context, self.table.pk, {'schemaRevision': 1, 'records': [
            {'values': {'code': 'C', 'quantity': '4'}},
            {'id': rows[0].pk, 'revision': 1, 'values': {'quantity': '5'}},
            {'values': {'code': 'D'}},
        ]})
        self.assertEqual([item['values']['code'] for item in result], ['C', 'A', 'D'])
        self.assertEqual(result[1]['values']['quantity'], '5')

    def test_mapped_import_reuses_batch_contract_without_row_query_growth(self):
        from .context import Context
        from .imports import apply
        plan = {'table_id': self.table.pk, 'schema_revision': 1, 'mapping': {'Code': 'code'}, 'key': 'code', 'mode': 'error'}
        with CaptureQueriesContext(connection) as queries:
            result = apply(Context(self.actor, self.project), plan, records=[
                (index + 2, {'Code': f'IMP-{index}'}) for index in range(30)
            ])
        self.assertEqual(result['created'], 30)
        self.assertEqual(result['versions'], [None] * 30)
        self.assertEqual(result['errors'], [])
        self.assertLess(len(queries), 180)

    def test_readonly_plugin_preparation_does_not_query_once_per_record(self):
        counts = []
        for size in (1, 30):
            with CaptureQueriesContext(connection) as queries:
                batch(self.context, self.table.pk, {'schemaRevision': 1, 'records': [
                    {'values': {'code': f'SCALE-{size}-{index}'}} for index in range(size)
                ]})
            counts.append(len(queries))
        self.assertLessEqual(counts[1], counts[0] + 8)
