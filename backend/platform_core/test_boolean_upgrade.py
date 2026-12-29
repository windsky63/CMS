from copy import deepcopy
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase, override_settings

from pipecloud.models import BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .context import Context


class BooleanFieldUpgradeTests(TransactionTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=directory.name)
        override.enable()
        self.addCleanup(override.disable)
        self.user = get_user_model().objects.create_superuser('boolean_upgrade', '', 'Test-password-682349')
        self.project = Project.objects.create(project_name='存量状态升级')
        self.ctx = Context(self.user, self.project)
        self.table = forms.save_definition(self.project, {'name': '原计划', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'completed_flag', 'label': '材料焊接状态', 'type': 'text', 'required': False, 'unique': False},
        ]})

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def row(self, value, code='A'):
        return forms.save_row(self.project, self.table.pk, {'schemaRevision': self.table.revision,
            'values': {'code': code, 'completed_flag': value}})

    def test_empty_table_backup_cannot_be_deleted(self):
        from . import files
        plan = self.service().propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        item = files.get(self.ctx, plan.backup_id)
        with self.assertRaises(ValidationError):
            files.change_deleted(self.ctx, item.pk, item.revision)

    def service(self):
        try:
            from . import boolean_upgrade
        except ImportError:
            self.fail('公共表单服务尚未提供原地布尔字段升级')
        return boolean_upgrade

    def test_preserves_field_key_and_ids_with_backup_and_strict_boolean_values(self):
        rows = [self.row(value, str(index)) for index, value in enumerate(['True', 'False', '是', '未完成', '', None])]
        upgrade = self.service()
        plan = upgrade.propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        self.assertTrue(plan.backup_id)
        self.assertEqual(self.table.rows.get(pk=rows[0].pk).values['completed_flag'], 'True')
        result = upgrade.apply(self.ctx, plan.pk)
        self.assertEqual(result.status, 'completed')
        self.table.refresh_from_db()
        self.assertEqual(next(field for field in self.table.fields if field['key'] == 'completed_flag')['type'], 'boolean')
        current = list(self.table.rows.order_by('pk'))
        self.assertEqual([row.pk for row in current], [row.pk for row in rows])
        self.assertEqual([row.values['completed_flag'] for row in current], [True, False, True, False, None, None])
        self.assertEqual(list(storage.table_model(self.table).objects.order_by('pk').values_list('completed_flag', flat=True)), [True, False, True, False, None, None])
        from . import files
        _, content = files.download(self.ctx, plan.backup_id, 1)
        import json
        try:
            backup = json.load(content)
        finally:
            content.close()
        self.assertEqual([row['value'] for row in backup['rows']], ['True', 'False', '是', '未完成', None, None])
        revisions = [row.revision for row in current]
        upgrade.apply(self.ctx, plan.pk)
        self.assertEqual(list(self.table.rows.order_by('pk').values_list('revision', flat=True)), revisions)
        self.assertFalse(self.table.schema_busy)

    def test_unknown_status_blocks_upgrade_without_metadata_or_data_change(self):
        row = self.row('待核实')
        upgrade = self.service()
        with self.assertRaises(ValidationError):
            upgrade.propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        self.table.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual(self.table.fields[1]['type'], 'text')
        self.assertEqual(row.values['completed_flag'], '待核实')
        self.assertFalse(self.table.schema_busy)

    def test_record_changed_after_preview_requires_a_new_preview(self):
        row = self.row('True')
        upgrade = self.service()
        plan = upgrade.propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        forms.save_row(self.project, self.table.pk, {'schemaRevision': self.table.revision, 'revision': row.revision,
            'values': {'code': 'A', 'completed_flag': 'False'}}, row.pk)
        with self.assertRaises(ValidationError):
            upgrade.apply(self.ctx, plan.pk)
        self.table.refresh_from_db()
        self.assertEqual(self.table.fields[1]['type'], 'text')
        self.assertFalse(self.table.schema_busy)

    def test_physical_failure_preserves_originals_and_retry_recovers(self):
        row = self.row('True')
        upgrade = self.service()
        plan = upgrade.propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        with patch('pipecloud.services.business_table_storage.swap_boolean_column', side_effect=RuntimeError('simulated DDL failure')):
            with self.assertRaises(RuntimeError):
                upgrade.apply(self.ctx, plan.pk)
        row.refresh_from_db()
        self.assertEqual(row.values['completed_flag'], 'True')
        self.table.refresh_from_db()
        self.assertTrue(self.table.schema_busy)
        from . import record_lifecycle
        from .record_context import mutation
        with mutation(self.user, self.project, source='test'), self.assertRaises(ValidationError):
            record_lifecycle.delete(self.project, self.user, self.table.pk, row.pk, row.revision)
        self.assertEqual(upgrade.apply(self.ctx, plan.pk).status, 'completed')
        row.refresh_from_db()
        self.assertIs(row.values['completed_flag'], True)

    def test_deleted_records_and_original_record_history_are_preserved(self):
        self.table.recycle_bin_enabled = True
        self.table.save(update_fields=['recycle_bin_enabled'])
        from . import record_lifecycle
        from .record_context import mutation
        row = self.row('False')
        with mutation(self.user, self.project, source='test'):
            record_lifecycle.delete(self.project, self.user, self.table.pk, row.pk, row.revision)
        upgrade = self.service()
        plan = upgrade.propose(self.ctx, self.table.pk, 'completed_flag', self.table.revision)
        upgrade.apply(self.ctx, plan.pk)
        from pipecloud.models import BusinessTableRow
        row = BusinessTableRow.all_objects.get(pk=row.pk)
        self.assertIs(row.values['completed_flag'], False)
        self.assertIsNotNone(row.platform_metadata.deleted_at)
        self.assertFalse(self.table.rows.exists())

    def test_busy_schema_does_not_return_partially_converted_record_values(self):
        self.row('True')
        BusinessTable.objects.filter(pk=self.table.pk).update(schema_busy=True)
        from .data import DataContext, query
        with self.assertRaises(ValidationError):
            query(DataContext(self.user, self.project), self.table.pk)
