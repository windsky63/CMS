import os
from pathlib import Path
import subprocess
from unittest import skipUnless

from django.test import LiveServerTestCase, override_settings
from pipecloud.models import BusinessTable
from pipecloud.services import business_table_storage as storage
from . import test_menu_provisioning as fixtures


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行后台布局与看板验收')
class ManagementDashboardBrowserTests(LiveServerTestCase):
    setUp = fixtures.PipeCloudMenuProvisioningTests.setUp
    enable = fixtures.PipeCloudMenuProvisioningTests.enable

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_management_scroll_return_and_application_dashboard(self):
        self.enable()
        self.client.force_login(self.user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,
             'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(self.project.pk)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/management-dashboard.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_assistant_chat_uniform_design_inputs_and_text_components(self):
        from platform_core.applications import ensure_applications
        from platform_core.models import PluginApplication
        from pipecloud.models import BusinessTableRow
        from .services import Repository
        self.enable()
        repo=Repository(self.project,self.user,'WeldLibraryRow')
        for seq,diameter,done in [('A','2',True),('B','6',False)]:
            BusinessTableRow.objects.create(table=repo.table,values={'library_seq':seq,'diameter':diameter,'completed_flag':done,'unit':'一单元'})
        ensure_applications()
        self.client.force_login(self.user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_PROJECT':str(self.project.pk),
             'ERP_PARSER_PROJECT':str(PluginApplication.objects.get(plugin_id='pcf_idf').project_id),
             'ERP_PREFAB_PROJECT':str(PluginApplication.objects.get(plugin_id='prefab_depth').project_id)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/assistant-designer.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']],PIPECLOUD_AI_API_KEY=''):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_dialog_style_and_button_contrast(self):
        self.enable()
        self.client.force_login(self.user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(self.project.pk)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/dialogs-style.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']]):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        print(result.stdout)

    def test_connection_recovery_theme_and_english_interfaces(self):
        from platform_core.applications import ensure_applications
        from platform_core.models import PluginApplication
        self.enable()
        ensure_applications()
        self.client.force_login(self.user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_PROJECT':str(self.project.pk),
             'ERP_PARSER_PROJECT':str(PluginApplication.objects.get(plugin_id='pcf_idf').project_id),
             'ERP_PREFAB_PROJECT':str(PluginApplication.objects.get(plugin_id='prefab_depth').project_id)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/localization-recovery.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']],PIPECLOUD_AI_API_KEY=''):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=240)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_scheduling_home_layout_header_and_bounded_designer_loading(self):
        from pipecloud.models import Project
        from pipecloud.services import business_tables as forms
        self.enable()
        other=Project.objects.create(project_name='Header switch target')
        table=forms.save_definition(self.project,{'name':'Review form','fields':[{'key':'code','label':'Code','type':'text','required':True,'unique':True}]})
        self.client.force_login(self.user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,
             'ERP_TEST_PROJECT':str(self.project.pk),'ERP_TEST_OTHER_PROJECT':str(other.pk),'ERP_TEST_TABLE':str(table.pk)}
        script=Path(__file__).resolve().parents[3]/'frontend/tests/platform-stability.browser.cjs'
        with override_settings(CSRF_TRUSTED_ORIGINS=[env['ERP_BROWSER_URL']],PIPECLOUD_AI_API_KEY=''):
            result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
