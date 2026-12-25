from django.contrib.auth import get_user_model
from django.test import TestCase
from pipecloud.models import Project, AccessRole, UserProjectRole
from platform_core.applications import create_application
from platform_core.models import PluginApplication
from django.core.exceptions import ValidationError
from platform_core.applications import visible_applications
from platform_core.registry import validation_plugins, installed


class ParserApplicationTests(TestCase):
    def test_parser_is_a_separate_application_type_and_permission_scoped_entry(self):
        admin=get_user_model().objects.create_superuser('parser-app-admin')
        member=get_user_model().objects.create_user('parser-app-member')
        app=Project.objects.create(project_name='设计文件解析应用')
        PluginApplication.objects.create(project=app,plugin_id='pcf_idf')
        self.client.force_login(admin)
        catalog=self.client.get('/api/pipecloud/projects/').json()
        self.assertNotIn('pcf_idf',[item['id'] for item in catalog['application_types']])
        self.assertNotIn('prefab_depth',[item['id'] for item in catalog['application_types']])
        row=next(item for item in catalog['rows'] if item['id']==app.pk)
        self.assertEqual(row['entry_path'],f'/pcf_idf?project_id={app.pk}')
        self.assertFalse(row['can_delete'])
        self.assertTrue(Project.objects.filter(pk=app.pk).exists())
        self.client.force_login(member)
        self.assertNotIn(app.pk,[item['id'] for item in self.client.get('/api/pipecloud/projects/').json()['rows']])
        role=AccessRole.objects.create(name='Parser reader',permissions=['project.view','pcf_idf.view'])
        UserProjectRole.objects.create(user=member,project=app,role=role)
        row=next(item for item in self.client.get('/api/pipecloud/projects/').json()['rows'] if item['id']==app.pk)
        self.assertEqual(row['entry_path'],f'/pcf_idf?project_id={app.pk}')

    def test_singleton_creation_and_deletion_are_enforced_by_backend(self):
        admin=get_user_model().objects.create_superuser('singleton-admin')
        self.client.force_login(admin)
        for plugin in ('pcf_idf','prefab_depth'):
            app=Project.objects.create(project_name=plugin)
            PluginApplication.objects.create(project=app,plugin_id=plugin)
            with self.assertRaises(ValidationError):
                create_application(admin,'Another',plugin)
            response=self.client.get(f'/api/pipecloud/projects/{app.pk}/deletion/')
            self.assertEqual(response.status_code,400,response.content)
            response=self.client.delete(f'/api/pipecloud/projects/{app.pk}/',{'name':plugin},content_type='application/json')
            self.assertEqual(response.status_code,400,response.content)
            self.assertTrue(Project.objects.filter(pk=app.pk).exists())

    def test_disabled_plugins_hide_default_apps_and_keep_their_data(self):
        from platform_core.models import ApplicationInstance
        normal=Project.objects.create(project_name='普通应用')
        targets=[]
        for plugin in ('pcf_idf','prefab_depth'):
            app=Project.objects.create(project_name=plugin)
            PluginApplication.objects.create(project=app,plugin_id=plugin)
            targets.append(app.pk)
            historical=Project.objects.create(project_name='旧实例')
            ApplicationInstance.objects.create(project=historical,plugin_id=plugin)
            self.assertFalse(visible_applications(Project.objects.filter(pk=historical.pk)).exists())
        self.assertEqual(visible_applications(Project.objects.filter(pk__in=targets)).count(),2)
        with validation_plugins([p for p in installed() if p.id not in {'pcf_idf','prefab_depth'}]):
            self.assertFalse(visible_applications(Project.objects.filter(pk__in=targets)).exists())
            self.assertTrue(visible_applications(Project.objects.filter(pk=normal.pk)).exists())
        self.assertEqual(Project.objects.filter(pk__in=targets).count(),2)
