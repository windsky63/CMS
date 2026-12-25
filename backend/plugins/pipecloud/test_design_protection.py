from copy import deepcopy
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase
from pipecloud.models import BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from platform_core.applications import create_application
from platform_core.data import DataContext
from platform_core.models import SchemaUpgrade
from platform_core import schema_upgrade,form_design
from .services import Repository


class DesignProtectionTests(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_superuser('design-owner')
        self.project=create_application(self.user,'Protected','pipecloud')
        self.table=Repository(self.project,self.user,'WeldLibraryRow').table
        self.client.force_login(self.user)
        self.path=f'/api/pipecloud/business-tables/{self.table.pk}/?project_id={self.project.pk}'

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def patch(self,fields):
        return self.client.patch(self.path,{'name':self.table.name,'fields':fields,'revision':self.table.revision},content_type='application/json')

    def test_structural_changes_are_rejected_on_empty_bound_forms(self):
        original=deepcopy(self.table.fields)
        variants=[original[:-1],[*original,{'key':'extra','label':'Extra','type':'text'}]]
        for attribute,value in [('required',True),('type','text'),('control','listing.phone')]:
            fields=deepcopy(original);target=next(field for field in fields if not field.get('required') and not field.get('unique'))
            target[attribute]=('number' if target['type']=='text' else 'text') if attribute=='type' else value;variants.append(fields)
        for fields in variants:
            response=self.patch(fields)
            self.assertEqual(response.status_code,400,response.content)
        self.table.refresh_from_db();self.assertEqual(self.table.fields,original)
        self.assertEqual(self.client.delete(self.path,{'revision':self.table.revision},content_type='application/json').status_code,400)

    def test_presentation_changes_still_work_and_policy_is_exposed(self):
        fields=deepcopy(self.table.fields);fields[0]['label']='Display label';fields[0]['layout']={'span':12}
        self.assertEqual(self.patch(fields).status_code,200)
        self.table.refresh_from_db()
        self.assertEqual(self.table.fields[0]['label'],'Display label')
        described=self.client.get(self.path).json()['table']
        self.assertTrue(described['design_policy']['schema_locked'])
        self.assertTrue(described['design_policy']['behavior_locked'])
        Repository(self.project,self.user,'WeldLibraryRow')

    def test_rules_and_generic_upgrades_cannot_bypass_protection(self):
        response=self.client.put(f'/api/pipecloud/platform/data/tables/{self.table.pk}/behavior/?project_id={self.project.pk}',{'revision':0,'formulas':{},'rules':[],'transitions':{},'locked_states':[]},content_type='application/json')
        self.assertEqual(response.status_code,400,response.content)
        ctx=DataContext(self.user,self.project)
        field={'key':'extra','label':'Extra','type':'text','required':False,'unique':False}
        with self.assertRaises(ValidationError):schema_upgrade.propose(ctx,self.table.pk,{'revision':self.table.revision,'fields':[field]})
        plan=SchemaUpgrade.objects.create(table=self.table,actor=self.user,before={'name':self.table.name,'fields':self.table.fields,'revision':self.table.revision,'rows':0},target_fields=[*self.table.fields,field])
        with self.assertRaises(ValidationError):schema_upgrade.apply(ctx,self.table.pk,plan.pk)
        self.table.refresh_from_db();self.assertFalse(self.table.schema_busy)

    def test_unbound_forms_remain_designable(self):
        table=forms.save_definition(self.project,{'name':'Manual','fields':[{'key':'code','label':'Code','type':'text','required':True,'unique':True}]})
        self.assertEqual(form_design.policy(table),{})
        changed=forms.save_definition(self.project,{'name':table.name,'fields':[*table.fields,{'key':'extra','label':'Extra','type':'text'}],'revision':table.revision},table.pk)
        self.assertEqual(len(changed.fields),2)
