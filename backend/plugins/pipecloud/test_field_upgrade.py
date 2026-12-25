from django.test import TransactionTestCase
from django.contrib.auth import get_user_model

from pipecloud.models import BusinessTable, BusinessTableRow
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.applications import create_application
from platform_core.job_worker import run_one
from platform_core.models import ApplicationPlugin, Job
from .services import Repository


class PipeCloudFieldUpgradeTests(TransactionTestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory
        from django.test import override_settings
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        override = override_settings(PRIVATE_MEDIA_ROOT=directory.name)
        override.enable()
        self.addCleanup(override.disable)
        self.user = get_user_model().objects.create_superuser('field_upgrade_owner', '', 'Test-password-583749')
        self.project = create_application(self.user, '旧版 PipeCloud 状态', 'pipecloud')
        self.client.force_login(self.user)
        self.url = f'/api/pipecloud/pipecloud/field-upgrade/?project_id={self.project.pk}'
        self.table = Repository(self.project, self.user, 'WeldingPlanRow').table
        old_fields = [{**field, 'type': 'text'} if field['key'] == 'completed_flag' else field for field in self.table.fields]
        from unittest.mock import patch
        # Seed the historical schema; ordinary user design now rejects this downgrade.
        with patch('platform_core.form_design.assert_definition'):
            self.table = forms.save_definition(self.project, {'name': self.table.name, 'fields': old_fields, 'revision': self.table.revision}, self.table.pk)
        ApplicationPlugin.objects.filter(project=self.project, plugin_id='pipecloud').update(initialized_version=2)

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def old_row(self, value):
        source = Repository(self.project, self.user, 'DataSourceFile')
        saved = source.save({'record_key': 'old-source', 'source_type': 'plan', 'source_key': 'old-plan',
                             'display_name': '旧计划', 'relative_path': 'erp://old/plan'}, schema_revision=source.table.revision)
        values = {field['key']: None for field in self.table.fields}
        values.update(record_key='old-plan-row', source_file=source.values(saved)['record_key'], completed_flag=value)
        row = BusinessTableRow.objects.create(table=self.table, values=values)
        storage.write_row(self.table, row)
        return row

    def test_explicit_preview_backup_and_job_apply_keep_existing_field_name(self):
        row = self.old_row('False')
        report = self.client.get(self.url)
        self.assertEqual(report.status_code, 200, report.content)
        self.assertTrue(report.json()['needed'])
        self.assertEqual(report.json()['report']['counts']['false'], 1)
        preview = self.client.post(self.url, {'action': 'preview', 'revision': self.table.revision}, content_type='application/json')
        self.assertEqual(preview.status_code, 200, preview.content)
        plan_id = preview.json()['plan']['id']
        response = self.client.post(self.url, {'action': 'apply', 'plan_id': plan_id}, content_type='application/json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(run_one())
        job = Job.objects.get(pk=response.json()['job']['id'])
        self.assertEqual(job.status, 'succeeded', job.error)
        self.table.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual(next(field for field in self.table.fields if field['key'] == 'completed_flag')['type'], 'boolean')
        self.assertIs(row.values['completed_flag'], False)
        self.assertFalse(self.client.get(self.url).json()['needed'])
        enabled = self.client.post(f'/api/pipecloud/projects/{self.project.pk}/plugins/pipecloud/enable/')
        self.assertEqual(enabled.status_code, 200, enabled.content)
        self.assertEqual(Repository(self.project, self.user, 'WeldingPlanRow').rows()[0]['id'], row.pk)

    def test_unknown_legacy_values_are_reported_without_automatic_conversion(self):
        row = self.old_row('需核实')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()['report']['can_apply'])
        self.assertEqual(response.json()['report']['errors'][0]['row_id'], row.pk)
        response = self.client.post(self.url, {'action': 'preview', 'revision': self.table.revision}, content_type='application/json')
        self.assertEqual(response.status_code, 400)
        row.refresh_from_db()
        self.assertEqual(row.values['completed_flag'], '需核实')
