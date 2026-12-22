import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from unittest import skipUnless
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from django.urls import include,path
from pipecloud.models import BusinessTable,ApplicationMenu,AccessRole
from pipecloud.services import business_table_storage as storage,rbac
from . import registry,applications
from .models import PluginApplication,PackFormBinding


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class ScaffoldBrowserTests(LiveServerTestCase):
    def test_generated_plugin_first_enable_entry_form_and_api(self):
        import plugins
        from backend.urls import urlpatterns
        repository=settings.BASE_DIR.parent
        target=repository/'frontend/src/plugins/browser_starter'
        self.assertFalse(target.exists(),'拒绝覆盖已有插件')
        module_spec=importlib.util.spec_from_file_location('browser_scaffold',repository/'scripts/create_plugin.py')
        generator=importlib.util.module_from_spec(module_spec);module_spec.loader.exec_module(generator)
        with TemporaryDirectory() as folder:
            root=Path(folder);generator.create(root,'browser_starter',with_data_pack=True)
            plugins.__path__.append(str(root/'backend/plugins'))
            shutil.copytree(root/'frontend/src/plugins/browser_starter',target)
            try:
                generated=__import__('plugins.browser_starter.manifest',fromlist=['plugin']).plugin
                urls=ModuleType('browser_scaffold_urls')
                urls.urlpatterns=[path('api/pipecloud/',include('plugins.browser_starter.urls')),*urlpatterns]
                with override_settings(BASE_DIR=root/'backend',ERP_ENABLED_PLUGINS=['listing','browser_starter'],ROOT_URLCONF=urls,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]),patch.dict(rbac.PERMISSIONS,generated.permissions):
                    registry.installed.cache_clear()
                    applications.ensure_applications();applications.ensure_applications()
                    application=PluginApplication.objects.get(plugin_id='browser_starter')
                    self.assertEqual(application.initialized_version,1)
                    self.assertEqual(PackFormBinding.objects.filter(plugin_id='browser_starter').count(),1)
                    self.assertEqual(len(ApplicationMenu.objects.get(project=application.project).nodes),1)
                    self.assertTrue(AccessRole.objects.filter(name='browser_starter:reader').exists())
                    user=get_user_model().objects.create_superuser('scaffold_browser','','Test-password-849372')
                    second = applications.create_application(user, 'Second workspace', 'browser_starter')
                    self.client.force_login(user)
                    ordinary = applications.create_application(user, 'Ordinary workspace')
                    self.assertEqual(self.client.get('/api/pipecloud/browser_starter/', {'project_id': ordinary.pk}).status_code, 403)
                    env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(second.pk)}
                    result=subprocess.run(['node',str(repository/'frontend/tests/scaffold.browser.cjs')],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                    self.assertFalse(PackFormBinding.objects.get(project=application.project,role='documents').table.rows.exists())
                    self.assertEqual(PackFormBinding.objects.get(project=second,role='documents').table.rows.get().values['code'],'GENERATED-001')
            finally:
                for table in BusinessTable.objects.all():storage.drop_table(table)
                registry.installed.cache_clear()
                plugins.__path__.remove(str(root/'backend/plugins'))
                for name in list(sys.modules):
                    if name=='plugins.browser_starter' or name.startswith('plugins.browser_starter.'):sys.modules.pop(name,None)
                # The exact absent-before-test child is the only generated path removed.
                if target.resolve().parent==(repository/'frontend/src/plugins').resolve():shutil.rmtree(target)
