import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project,BusinessTable
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .models import FileReference


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class NativeFieldsBrowserTests(LiveServerTestCase):
    def test_native_editor_and_automatic_attachment(self):
        with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('fields_browser','','Test-password-849372')
            app=Project.objects.create(project_name='字段浏览器验收')
            fields=[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]+[
                {'key':kind,'label':kind,'type':kind,**({'options':['新建','完成']} if kind=='enum' else {})} for kind in ('integer','money','datetime','enum','json','attachment')]
            table=forms.save_definition(app,{'name':'原生字段','fields':fields})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            script=Path(__file__).resolve().parents[2]/'frontend/tests/fields.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=100)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                row=table.rows.get();self.assertEqual(row.values['integer'],'9223372036854775807')
                self.assertEqual(row.values['money'],'12.30');self.assertEqual(row.values['json'],{'ready':True})
                self.assertEqual(FileReference.objects.get(row=row).file_id,row.values['attachment'][0])
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
