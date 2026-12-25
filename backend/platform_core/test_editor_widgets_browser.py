import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.auth import get_user_model
from django.test import LiveServerTestCase, override_settings
from pipecloud.models import Project, BusinessTable
from pipecloud.services import business_tables as forms, business_table_storage as storage
from plugins.notifications.models import Notification


@skipUnless(os.environ.get('ERP_BROWSER_URL'),'设置 ERP_BROWSER_URL 后执行编辑器与消息中心浏览器验收')
class EditorWidgetsBrowserTests(LiveServerTestCase):
    def test_confirmation_controls_and_message_cards(self):
        user=get_user_model().objects.create_superuser('editor-widgets-browser')
        other_user=get_user_model().objects.create_user('message-foreign-browser')
        app=Project.objects.create(project_name='控件与消息验收')
        other=Project.objects.create(project_name='另一消息应用')
        table=forms.save_definition(app,{'name':'控件表单','fields':[{'key':'code','label':'编号','type':'text','required':True,'unique':True}]})
        for index in range(24):Notification.objects.create(project=app,user=user,key=f'browser.{index}',title=f'验收消息 {index}',resource={'type':'application'},read=index==0)
        for index in range(2):Notification.objects.create(project=other,user=user,key=f'other-browser.{index}',title=f'另一应用消息 {index}',resource={'type':'application'})
        Notification.objects.create(project=app,user=other_user,key='private-browser',title='别人的私信',resource={'type':'application'})
        self.client.force_login(user)
        env={**os.environ,'ERP_TEST_BACKEND':self.live_server_url,'ERP_TEST_SESSION':self.client.session.session_key,'ERP_TEST_PROJECT':str(app.pk),'ERP_TEST_TABLE':str(table.pk)}
        try:
            with TemporaryDirectory() as directory,override_settings(PRIVATE_MEDIA_ROOT=directory,CSRF_TRUSTED_ORIGINS=[os.environ['ERP_BROWSER_URL']]):
                result=subprocess.run(['node',str(Path(__file__).resolve().parents[2]/'frontend/tests/editor-widgets.browser.cjs')],env=env,capture_output=True,text=True,encoding='utf-8',timeout=180)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            table.refresh_from_db();self.assertEqual(len(table.fields),9)
            row=table.rows.get()
            self.assertEqual(row.values['field_1'],'第一行\n第二行')
            self.assertEqual(row.values['field_2'],'选项一')
            self.assertEqual(row.values['field_3'],['选项二'])
            self.assertEqual(len(row.values['field_4']),1)
            self.assertEqual(row.values['field_5'],'name@example.com')
            self.assertEqual(row.values['field_8'],'4')
            self.assertFalse(Notification.objects.get(user=other_user).read)
        finally:
            for item in BusinessTable.objects.all():storage.drop_table(item)
