import os
import subprocess
from pathlib import Path
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import ApplicationMenu, BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage


@skipUnless(os.environ.get('ERP_BROWSER_URL'), '设置 ERP_BROWSER_URL 后执行浏览器验收')
class MenuDesignBrowserTests(LiveServerTestCase):
    def test_design_header_and_menu_expansion_persist(self):
        user=get_user_model().objects.create_superuser('menu_expansion_admin','','Test-password-849372')
        app=Project.objects.create(project_name='菜单状态验收')
        other=Project.objects.create(project_name='其他应用菜单状态')
        tables=[]
        for project in (app,other):
            table=forms.save_definition(project,{'name':'嵌套表单','fields':[
                {'key':'code','label':'编号','type':'text','unique':True,'required':True},
            ]})
            tables.append(table)
            ApplicationMenu.objects.create(project=project,nodes=[
                {'id':'root','kind':'group','name':'主分组','children':[
                    {'id':'nested','kind':'group','name':'子分组','children':[
                        {'id':'form','kind':'form','table_id':table.pk,'name':table.name},
                    ]},
                ]},
                {'id':'other','kind':'group','name':'其他分组','children':[]},
            ])
        self.client.force_login(user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,
             'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk),
             'ERP_TEST_OTHER_PROJECT':str(other.pk),'ERP_TEST_TABLE':str(tables[0].pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result=subprocess.run(['node',str(Path(__file__).resolve().parents[2]/'frontend/tests/application-design-layout.browser.cjs')],
                    env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        finally:
            for table in BusinessTable.objects.all():
                storage.drop_table(table)

    def test_menu_delete_actions_and_protected_form(self):
        from .models import PluginConfiguration
        user = get_user_model().objects.create_superuser('menu_delete_browser', '', 'Test-password-849372')
        app = Project.objects.create(project_name='菜单删除验收')
        key = {'key':'code','label':'编号','type':'text','unique':True,'required':True}
        target = forms.save_definition(app, {'name':'待删除表单','fields':[key]})
        source = forms.save_definition(app, {'name':'保留来源','fields':[key]})
        protected = forms.save_definition(app, {'name':'受保护表单','fields':[key]})
        forms.save_definition(app, {'name':'引用表单','fields':[key,{
            'key':'ref','label':'引用','type':'text','reference':{'table':f'custom:{protected.pk}','field':'code'}}]})
        for table in (target, source):
            forms.save_row(app, table.pk, {'schemaRevision':table.revision,'values':{'code':'ONE'}})
        ApplicationMenu.objects.create(project=app, nodes=[{
            'id':'group','kind':'group','name':'分组','children':[
                {'id':'form','kind':'form','name':'待删除表单','table_id':target.pk},
                {'id':'protected','kind':'form','name':'受保护表单','table_id':protected.pk},
                {'id':'board-one','kind':'dashboard','name':'待删除看板'}]},
            {'id':'empty','kind':'group','name':'空分组','children':[]}])
        config = PluginConfiguration.objects.create(project=app, plugin_id='dashboard', values={'widgets':[
            {'id':'pboard_one__metric','title':'指标','table_id':source.pk,'chart':'table','query':{'metrics':[{'name':'total','op':'count'}]}}]})
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND':self.live_server_url,
               'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk),'ERP_TEST_TABLE':str(target.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node',str(Path(__file__).resolve().parents[2]/'frontend/tests/menu-delete.browser.cjs')],
                                        env=env,capture_output=True,text=True,encoding='utf-8',timeout=150)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            config.refresh_from_db()
            self.assertEqual(config.values['widgets'],[])
            self.assertFalse(BusinessTable.objects.filter(pk=target.pk).exists())
            self.assertEqual(source.rows.count(),1)
            self.assertTrue(BusinessTable.objects.filter(pk=protected.pk).exists())
        finally:
            for item in [target,*BusinessTable.objects.all()]:
                storage.drop_table(item)

    def test_new_nodes_append_to_selected_parent(self):
        user = get_user_model().objects.create_superuser('menu_create_admin', '', 'Test-password-849372')
        app = Project.objects.create(project_name='菜单新建验收')
        table = forms.save_definition(app, {'name': '原有表单', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'unique': True, 'required': True},
        ]})
        ApplicationMenu.objects.create(project=app, nodes=[{
            'id': 'one', 'kind': 'group', 'name': '测试1', 'children': [
                {'id': 'form', 'kind': 'form', 'table_id': table.pk, 'name': '原有表单'}]},
            {'id': 'other', 'kind': 'group', 'name': '根目录末项', 'children': []}])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/menu-create.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            nodes = ApplicationMenu.objects.get(project=app).nodes
            self.assertEqual([node['id'] for node in nodes], ['one', 'other'])
            self.assertEqual([node['name'] for node in nodes[0]['children']],
                             ['原有表单', '新建子看板', '新建子表单', '新建子分组'])
        finally:
            for item in BusinessTable.objects.all():
                storage.drop_table(item)

    def test_menu_drag_order_and_hierarchy(self):
        user = get_user_model().objects.create_superuser('menu_drag_admin', '', 'Test-password-849372')
        app = Project.objects.create(project_name='菜单拖拽验收')
        table = forms.save_definition(app, {'name': '测试', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'unique': True, 'required': True},
        ]})
        ApplicationMenu.objects.create(project=app, nodes=[{
            'id': 'one', 'kind': 'group', 'name': '测试1', 'children': [
                {'id': 'form', 'kind': 'form', 'table_id': table.pk, 'name': '测试'},
                {'id': 'sub', 'kind': 'group', 'name': '测试2', 'children': [
                    {'id': 'three', 'kind': 'dashboard', 'name': '测试3'}]},
                {'id': 'four', 'kind': 'dashboard', 'name': '测试4'},
            ]}, {'id': 'other', 'kind': 'group', 'name': '其他分组', 'children': []}])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/menu-drag.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=150)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            nodes = ApplicationMenu.objects.get(project=app).nodes
            self.assertEqual([node['id'] for node in nodes[0]['children']], ['form'])
            moved = nodes[1]['children'][0]
            self.assertEqual(moved['id'], 'sub')
            self.assertEqual([node['id'] for node in moved['children']], ['three', 'four'])
        finally:
            for item in BusinessTable.objects.all():
                storage.drop_table(item)

    def test_menu_application_properties_and_field_deletion(self):
        user = get_user_model().objects.create_superuser('menu_design_admin', '', 'Test-password-849372')
        app = Project.objects.create(project_name='界面验收应用')
        table = forms.save_definition(app, {'name': '测试表单', 'fields': [
            {'key': 'code', 'label': '编号', 'type': 'text', 'unique': True, 'required': True},
            {'key': 'note', 'label': '备注', 'type': 'text'},
        ]})
        ApplicationMenu.objects.create(project=app, nodes=[{
            'id': 'group', 'kind': 'group', 'name': '这是一个超长的层级名称用于验证省略后的完整名称提示',
            'children': [{'id': 'form', 'kind': 'form', 'table_id': table.pk,
                          'name': '这是一个超长的表单名称用于验证省略后的完整名称提示'}],
        }])
        self.client.force_login(user)
        env = {**os.environ, 'ERP_TEST_BACKEND': self.live_server_url,
               'ERP_TEST_SESSION': self.client.session.session_key,
               'ERP_TEST_PROJECT': str(app.pk), 'ERP_TEST_TABLE': str(table.pk)}
        try:
            with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result = subprocess.run(['node', str(Path(__file__).resolve().parents[2] / 'frontend/tests/menu-design.browser.cjs')],
                                        env=env, capture_output=True, text=True, encoding='utf-8', timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            app.refresh_from_db(); table.refresh_from_db()
            self.assertEqual(app.project_name, '修改后的应用名称')
            self.assertEqual(app.icon, 'purchase')
            self.assertEqual([field['key'] for field in table.fields], ['code'])
        finally:
            for item in BusinessTable.objects.all():
                storage.drop_table(item)
