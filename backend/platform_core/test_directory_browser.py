import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase,override_settings
from pipecloud.models import Project,AccessRole,UserProjectRole,BusinessTable,WorkflowTask
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .context import Context
from . import directory
from .models import Department,Dictionary,ApplicationPerson


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行真实浏览器验收')
class DirectoryBrowserTests(LiveServerTestCase):
    def test_organization_dictionary_and_person_field(self):
        with override_settings(CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
            user=get_user_model().objects.create_superuser('directory_browser','','Test-password-849372')
            manager=get_user_model().objects.create_user('browser_manager',first_name='工长')
            app=Project.objects.create(project_name='组织浏览器验收')
            role=AccessRole.objects.create(name='应用成员',permissions=['project.view','form.view'])
            UserProjectRole.objects.create(user=manager,project=app,role=role)
            dictionary=directory.save_dictionary(Context(user,app),{'code':'unit','name':'计量单位','items':[{'key':'m','label':'米'}]})
            table=forms.save_definition(app,{'name':'人员字典表','fields':[
                {'key':'code','label':'编号','type':'text','required':True,'unique':True},
                {'key':'owner','label':'经办人','type':'member'},
                {'key':'unit','label':'单位','type':'dictionary','dictionary':{'scope':'application','code':dictionary.code}}]})
            self.client.force_login(user)
            env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk)}
            script=Path(__file__).resolve().parents[2]/'frontend/tests/directory.browser.cjs'
            try:
                result=subprocess.run(['node',str(script)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=120)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                row=table.rows.get();self.assertEqual(row.values['owner'],manager.pk);self.assertEqual(row.values['unit'],'m')
                self.assertEqual(Department.objects.get(project=app).manager_id,manager.pk)
                self.assertEqual(ApplicationPerson.objects.get(project=app,user=manager).department_id,Department.objects.get(project=app).pk)
                self.assertEqual(WorkflowTask.objects.get(instance__row__table=table).user_id,manager.pk)
                self.assertEqual(Dictionary.objects.filter(project=app).count(),1)
            finally:
                for item in BusinessTable.objects.all():storage.drop_table(item)
