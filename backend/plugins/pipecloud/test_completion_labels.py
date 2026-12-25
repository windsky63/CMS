from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.db import connection, transaction
from django.test import TransactionTestCase

from pipecloud.models import ApplicationMenu, BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .models import MenuProvisioningAudit, ProvisionedForm
from .services import role_spec


class CompletionLabelTests(TransactionTestCase):
    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def repair(self):
        migration = import_module('plugins.pipecloud.migrations.0009_completion_record_display_name')
        with transaction.atomic():
            migration.rename_defaults(apps, SimpleNamespace(connection=connection))

    def create(self, name, menu_name):
        project = Project.objects.create(project_name='名称修复测试')
        table = forms.save_definition(project, {'name': name, 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
        ]})
        ProvisionedForm.objects.create(project=project, role='WeldCompletionRecord', table=table)
        menu = ApplicationMenu.objects.create(project=project, nodes=[
            {'id': 'execution', 'kind': 'group', 'name': '施工与质量', 'children': [
                {'id': 'completion', 'kind': 'form', 'name': menu_name, 'table_id': table.pk},
            ]},
        ])
        return project, table, menu

    def test_default_name_is_corrected_once_and_records_are_preserved(self):
        project, table, menu = self.create('PipeCloud · WeldCompletionRecord', 'WeldCompletionRecord')
        record = forms.save_row(project, table.pk, {'schemaRevision': table.revision, 'values': {'code': 'KEEP'}})
        before = table.revision
        self.repair()
        self.repair()
        table.refresh_from_db()
        menu.refresh_from_db()
        self.assertEqual(role_spec('WeldCompletionRecord')['name'], '焊口完成记录')
        self.assertEqual(table.name, 'PipeCloud · 焊口完成记录')
        self.assertEqual(table.revision, before + 1)
        self.assertEqual(table.rows.get(pk=record.pk).values, {'code': 'KEEP'})
        self.assertEqual(menu.nodes[0]['children'][0]['name'], '焊口完成记录')
        self.assertEqual(MenuProvisioningAudit.objects.filter(project=project).count(), 1)

    def test_custom_names_and_unowned_tables_are_preserved(self):
        project, table, menu = self.create('人工命名的完工台账', '完工记录入口')
        manual = forms.save_definition(project, {'name': 'PipeCloud · WeldCompletionRecord', 'fields': table.fields})
        self.repair()
        table.refresh_from_db()
        menu.refresh_from_db()
        manual.refresh_from_db()
        self.assertEqual(table.name, '人工命名的完工台账')
        self.assertEqual(menu.nodes[0]['children'][0]['name'], '完工记录入口')
        self.assertEqual(manual.name, 'PipeCloud · WeldCompletionRecord')
        self.assertFalse(MenuProvisioningAudit.objects.filter(project=project).exists())
