from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from django.test import TransactionTestCase
from pipecloud.models import BusinessTable, BusinessTableRow
from pipecloud.services import business_tables as forms, business_table_storage as storage
from . import bootstrap, services
from .models import FormBinding, ProvisionedForm
from .retirement import retire
from . import test_menu_provisioning as fixtures


class RecordMetadataRetirementTests(TransactionTestCase):
    setUp=fixtures.PipeCloudMenuProvisioningTests.setUp
    enable=fixtures.PipeCloudMenuProvisioningTests.enable

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def legacy(self):
        self.enable()
        role='WeldRecordMetadata';spec=services.retired_specs()[role]
        target=FormBinding.objects.get(workspace__project=self.project,role='InitializationWeldRow')
        fields=deepcopy(spec['fields'])
        for field in fields:
            if field['key']=='weld':field['reference']={'table':f'custom:{target.table_id}','field':'record_key'}
        table=forms.save_definition(self.project,{'name':f'PipeCloud · {spec["name"]}','fields':fields})
        ProvisionedForm.objects.create(project=self.project,role=role,table=table)
        FormBinding.objects.create(workspace=target.workspace,role=role,table=table,fields={field['key']:field['key'] for field in fields})
        return table

    def test_empty_generated_legacy_table_and_fields_are_removed_idempotently(self):
        table=self.legacy();table_id=table.pk
        bootstrap.initialize(self.project)
        self.assertFalse(BusinessTable.objects.filter(pk=table_id).exists())
        self.assertFalse(FormBinding.objects.filter(workspace__project=self.project,role='WeldRecordMetadata').exists())
        self.assertEqual(BusinessTable.objects.filter(project=self.project).count(),44)
        bootstrap.initialize(self.project)
        self.assertEqual(BusinessTable.objects.filter(project=self.project).count(),44)

    def test_existing_values_are_retained_without_backup_and_archived_before_removal(self):
        table=self.legacy();table_id=table.pk
        values={'record_key':'legacy','weld':'original','created_by':'Original owner'}
        BusinessTableRow.objects.create(table=table,values=values)
        self.assertTrue(retire(self.project)[0]['retained'])
        self.assertTrue(BusinessTable.objects.filter(pk=table_id).exists())
        with TemporaryDirectory() as directory:
            result=retire(self.project,directory)[0]
            archive=json.loads(Path(result['backup']).read_text(encoding='utf-8'))
            self.assertEqual(archive['records'][0]['values'],values)
            self.assertEqual(archive['fields'],table.fields)
        self.assertFalse(BusinessTable.objects.filter(pk=table_id).exists())

    def test_manually_named_form_is_not_removed(self):
        self.enable()
        manual=forms.save_definition(self.project,{'name':'记录管理表','fields':[{'key':'code','label':'Code','type':'text','required':True,'unique':True}]})
        self.assertEqual(retire(self.project),[])
        self.assertTrue(BusinessTable.objects.filter(pk=manual.pk).exists())
