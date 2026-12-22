import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TransactionTestCase,override_settings
from pipecloud.models import Project,BusinessTable,ApplicationMenu,AccessRole
from pipecloud.services import business_table_storage as storage
from .registry import Plugin
from .models import PackFormBinding,PluginApplication
from .data_packs import initialize,binding
from .applications import initialize_application


class DataPackTests(TransactionTestCase):
    def setUp(self):
        self.directory=TemporaryDirectory();self.root=Path(self.directory.name)
        self.settings=override_settings(BASE_DIR=self.root);self.settings.enable()
        self.path=self.root/'initial_data/example';self.path.mkdir(parents=True)
        self.project=Project.objects.create(project_name='新插件应用')
        self.plugin=Plugin('example',default_application={'name':'示例','entry':'/example'},data_pack='v1.json')
        self.pack={'version':1,'forms':[
            {'role':'lines','name':'明细','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True},{'key':'order','label':'订单','type':'text','reference':{'role':'orders','field':'code'}}]},
            {'role':'orders','name':'订单','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]}],
            'roles':[{'key':'reader','name':'读者','permissions':['project.view','form.view']}],'menu':['orders','lines']}
        self.save()

    def save(self):self.path.joinpath('v1.json').write_text(json.dumps(self.pack,ensure_ascii=False),encoding='utf-8')

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        self.settings.disable();self.directory.cleanup();super().tearDown()

    def test_stable_roles_relations_menu_and_repeat_preserve_customization(self):
        initialize(self.plugin,self.project)
        orders=binding(self.project,'example','orders');lines=binding(self.project,'example','lines')
        self.assertEqual(lines.fields[1]['reference']['table'],f'custom:{orders.pk}')
        menu=ApplicationMenu.objects.get(project=self.project);menu.nodes=[];menu.save()
        role=AccessRole.objects.get(name='example:reader');role.permissions=['project.view'];role.save()
        orders.name='自定义名';orders.save()
        initialize(self.plugin,self.project)
        self.assertEqual(BusinessTable.objects.count(),2);self.assertEqual(PackFormBinding.objects.count(),2)
        role.refresh_from_db();menu.refresh_from_db();orders.refresh_from_db()
        self.assertEqual(role.permissions,['project.view']);self.assertEqual(menu.nodes,[]);self.assertEqual(orders.name,'自定义名')

    def test_structural_change_requires_explicit_upgrade(self):
        initialize(self.plugin,self.project)
        self.pack['forms'][1]['fields'].append({'key':'amount','label':'金额','type':'money'})
        self.save()
        with self.assertRaises(ValidationError):initialize(self.plugin,self.project)
        self.assertEqual(len(binding(self.project,'example','orders').fields),1)

    def test_cycle_rejected_before_any_form_created(self):
        self.pack['forms'][1]['fields'].append({'key':'line','label':'行','type':'text','reference':{'role':'lines','field':'code'}});self.save()
        with self.assertRaises(ValidationError):initialize(self.plugin,self.project)
        self.assertFalse(BusinessTable.objects.exists())

    def test_application_first_enable_records_version_only_after_success(self):
        app=PluginApplication.objects.create(plugin_id='example',project=self.project)
        initialize_application(self.plugin,app);app.refresh_from_db()
        self.assertEqual(app.initialized_version,1);self.assertEqual(PackFormBinding.objects.count(),2)
        initialize_application(self.plugin,app);self.assertEqual(BusinessTable.objects.count(),2)

    def test_partial_failure_resumes_existing_forms(self):
        from . import data_packs
        original=data_packs.forms.save_definition;calls=[0]
        def fail(*args,**kwargs):
            calls[0]+=1
            if calls[0]==2:raise RuntimeError('模拟中断')
            return original(*args,**kwargs)
        with patch('platform_core.data_packs.forms.save_definition',side_effect=fail),self.assertRaises(RuntimeError):initialize(self.plugin,self.project)
        self.assertEqual(BusinessTable.objects.count(),1)
        initialize(self.plugin,self.project);self.assertEqual(BusinessTable.objects.count(),2)
