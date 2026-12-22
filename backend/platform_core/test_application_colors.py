from django.contrib.auth import get_user_model
from django.test import TestCase
from pipecloud.models import Project


class ApplicationColorTests(TestCase):
    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('colors_admin','','Test-password-849372')
        self.member=get_user_model().objects.create_user('colors_member')
        self.project=Project.objects.create(project_name='原有应用')
        self.url=f'/api/pipecloud/projects/{self.project.pk}/'
        self.client.force_login(self.admin)

    def test_existing_apps_default_to_automatic_and_colors_persist(self):
        self.assertEqual(self.project.icon_background,'')
        result=self.client.patch(self.url,{'icon_background':'#12ab34'},content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(result.json()['icon_background'],'#12AB34')
        self.project.refresh_from_db()
        self.assertEqual(self.project.icon_background,'#12AB34')
        self.assertEqual(self.project.project_name,'原有应用')
        result=self.client.patch(self.url,{'icon_background':''},content_type='application/json')
        self.assertEqual(result.status_code,200)

    def test_invalid_or_transparent_colors_cannot_be_saved(self):
        for value in ('red','#123','#12345678','rgb(1,2,3)','url(test)',None,{},3):
            with self.subTest(value=value):
                result=self.client.patch(self.url,{'icon_background':value},content_type='application/json')
                self.assertEqual(result.status_code,400,result.content)
        self.project.refresh_from_db()
        self.assertEqual(self.project.icon_background,'')

    def test_create_color_and_backend_permissions(self):
        result=self.client.post('/api/pipecloud/projects/',{'name':'彩色应用','icon_background':'#123456'},content_type='application/json')
        self.assertEqual(result.status_code,201,result.content)
        self.assertEqual(result.json()['icon_background'],'#123456')
        self.client.force_login(self.member)
        self.assertEqual(self.client.patch(self.url,{'icon_background':'#000000'},content_type='application/json').status_code,403)
