import os
from pathlib import Path
import subprocess
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable, BusinessTableRow, ApplicationMenu, FormPresentation
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .models import FormTemplate, RegistrationPolicy, RoleScopePolicy
from .preset_roles import ensure
from .role_access import default_role


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class TemplatesAndRolesBrowserTests(LiveServerTestCase):
    def test_edit_preset_default_role_and_template_creation(self):
        admin=get_user_model().objects.create_superuser('templates-browser')
        preset=ensure();default_role()
        source=Project.objects.create(project_name='Source browser app')
        target=Project.objects.create(project_name='Target browser app')
        table=forms.save_definition(source,{'name':'Source browser form','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'quantity','label':'数量','type':'integer'}]})
        BusinessTableRow.objects.create(table=table,values={'code':'source-secret','quantity':8})
        FormPresentation.objects.create(table=table,columns=['quantity','code'],description='Portable description',title_field='code')
        ApplicationMenu.objects.create(project=source,nodes=[{'id':f'form-{table.pk}','kind':'form','name':table.name,'table_id':table.pk}])
        self.client.force_login(admin)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_SOURCE_APP':str(source.pk),'ERP_TARGET_APP':str(target.pk),'ERP_SOURCE_TABLE':str(table.pk)}
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            script=Path(__file__).resolve().parents[2]/'frontend/tests/templates-roles.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=150)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                preset.refresh_from_db()
                self.assertEqual(preset.name,'可编辑预设管理员')
                self.assertIn('project.delete',preset.permissions)
                self.assertEqual(RegistrationPolicy.objects.get(pk=1).default_role_id,preset.pk)
                self.assertTrue(RoleScopePolicy.objects.get(role=preset).all_applications)
                copied=BusinessTable.objects.get(project=target,name='Template-created browser form')
                self.assertEqual(copied.fields,table.fields)
                self.assertEqual(copied.rows.count(),0)
                self.assertEqual(copied.presentation.columns,['quantity','code'])
                self.assertEqual(FormTemplate.objects.count(),2)
                self.assertFalse(BusinessTable.objects.filter(name='Independently designed template').exists())
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
