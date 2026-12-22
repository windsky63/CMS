from django.test import SimpleTestCase, TestCase
from django.core.exceptions import ImproperlyConfigured
from .registry import Plugin, validate, installed
from .events import subscribe, publish

class RegistryTests(SimpleTestCase):
    def test_disabled_plugin_has_no_registered_routes(self):
        from django.test import override_settings
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                from .registry import urls
                # Inspect included patterns without changing the process URL cache.
                patterns=urls()
                self.assertEqual(len(patterns),1)
                self.assertEqual(patterns[0].urlconf_name.__name__,'plugins.listing.urls')
            finally: installed.cache_clear()

    def test_scaffold_creates_paired_plugin(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import importlib.util
        from django.conf import settings
        spec=importlib.util.spec_from_file_location('scaffold',settings.BASE_DIR.parent/'scripts/create_plugin.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with TemporaryDirectory() as folder:
            root=Path(folder);module.create(root,'example_feature')
            self.assertTrue((root/'backend/plugins/example_feature/manifest.py').exists())
            self.assertTrue((root/'frontend/src/plugins/example_feature/Designer.vue').exists())
            with self.assertRaises(ValueError):module.create(root,'../unsafe')
            with self.assertRaises(ValueError):module.create(root,'example_feature')
    def test_dependency_order(self):
        self.assertEqual([p.id for p in validate([Plugin('b',requires=('a',)),Plugin('a')])],['a','b'])

    def test_scaffold_data_pack_has_stable_roles_and_valid_manifest(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import importlib.util,json
        from django.conf import settings
        spec=importlib.util.spec_from_file_location('pack_scaffold',settings.BASE_DIR.parent/'scripts/create_plugin.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with TemporaryDirectory() as directory:
            root=Path(directory);module.create(root,'starter_example',with_data_pack=True)
            pack=json.loads((root/'backend/initial_data/starter_example/v1.json').read_text(encoding='utf-8'))
            self.assertEqual(pack['forms'][0]['role'],'documents')
            self.assertEqual(pack['menu'],['documents'])
            manifest=importlib.util.spec_from_file_location('starter_manifest',root/'backend/plugins/starter_example/manifest.py')
            loaded=importlib.util.module_from_spec(manifest);manifest.loader.exec_module(loaded)
            self.assertEqual(validate([loaded.plugin])[0].data_pack,'v1.json')
            self.assertTrue((root/'frontend/src/plugins/starter_example/Workspace.vue').exists())
    def test_job_contract_requires_local_callbacks_and_bounded_limits(self):
        spec={'title':'任务','handler':'plugins.example.tasks.run','authorize':'plugins.example.tasks.authorize'}
        self.assertEqual(validate([Plugin('example',job_handlers={'example.run':spec})])[0].job_handlers['example.run'],spec)
        for changes in ({'handler':'os.system'},{'authorize':'plugins.other.authorize'},{'timeout':0},{'attempts':6}):
            with self.subTest(changes=changes),self.assertRaises(ImproperlyConfigured):
                validate([Plugin('example',job_handlers={'example.run':{**spec,**changes}})])
        with self.assertRaises(ImproperlyConfigured):
            validate([Plugin('platform',job_handlers={'platform.export_csv':{'title':'冲突','handler':'plugins.platform.run','authorize':'plugins.platform.authorize'}})])
    def test_invalid_contracts(self):
        cases=[[Plugin('a'),Plugin('a')],[Plugin('a',requires=('b',))],[Plugin('a',api_version=2)],
               [Plugin('a',requires=('b',)),Plugin('b',requires=('a',))],
               [Plugin('a',permissions={'x':('x','x')}),Plugin('b',permissions={'x':('x','x')})]]
        for plugins in cases:
            with self.subTest(plugins=plugins),self.assertRaises(ImproperlyConfigured):validate(plugins)
    def test_installed_modules(self):
        self.assertTrue({'approval','listing','dashboard','assistant','notifications'}.issubset({p.id for p in installed()}))

class EventTests(TestCase):
    def test_rollback_does_not_deliver(self):
        from django.db import transaction
        calls=[]
        subscribe('test.rollback','test',lambda **payload:calls.append(payload))
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    publish('test.rollback',value=1)
                    raise ValueError('rollback')
            except ValueError: pass
        self.assertEqual(calls,[])
    def test_after_commit_and_registration_idempotency(self):
        calls=[]
        subscribe('test.event','test',lambda **payload:calls.append(payload))
        subscribe('test.event','test',lambda **payload:calls.append(payload))
        with self.captureOnCommitCallbacks(execute=True):
            publish('test.event',value=1)
            self.assertEqual(calls,[])
        self.assertEqual(calls,[{'value':1}])
