import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable, ApplicationMenu
from pipecloud.services import business_tables as forms, business_table_storage as storage
from .application_features import enable_application_plugin
from .role_access import default_role
from .models import RoleApplicationAccess


@skipUnless(os.environ.get('ERP_BROWSER_URL'), 'Set ERP_BROWSER_URL for browser integration')
class InterfacePolishBrowserTests(LiveServerTestCase):
    def test_application_navigation_design_tabs_and_role_scope_tree(self):
        admin = get_user_model().objects.create_superuser('interface_browser_admin', '', 'Browser-test-password-1029')
        app = Project.objects.create(project_name='应用界面验收')
        tables = [forms.save_definition(app, {'name': name, 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'amount', 'label': '数量', 'type': 'number'}]}) for name in ['主表单', '嵌套表单']]
        ApplicationMenu.objects.create(project=app, nodes=[{'id': 'manual', 'name': '人工表单', 'kind': 'group', 'children': [
            {'id': 'manual-form', 'name': tables[0].name, 'kind': 'form', 'table_id': tables[0].pk},
            {'id': 'nested', 'name': '子层级', 'kind': 'group', 'children': [
                {'id': 'nested-form', 'name': tables[1].name, 'kind': 'form', 'table_id': tables[1].pk}]}]},
            *[{'id': f'group-{i}', 'name': f'菜单层级 {i}', 'kind': 'group', 'children': []} for i in range(25)]])
        try:
            enable_application_plugin(app, admin, 'pipecloud')
            role = default_role()
            self.client.force_login(admin)
            env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url, 'ERP_TEST_SESSION': self.client.session.session_key,
                'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(tables[0].pk)}
            script = Path(__file__).resolve().parents[2] / 'frontend/tests/interface-polish.browser.cjs'
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(script)], env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            scope = RoleApplicationAccess.objects.get(role=role, project=app)
            self.assertEqual(scope.groups, ['manual'])
            self.assertFalse(scope.all_forms)
        finally:
            for table in BusinessTable.objects.all(): storage.drop_table(table)
