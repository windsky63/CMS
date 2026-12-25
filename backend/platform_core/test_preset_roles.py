from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from tempfile import TemporaryDirectory
from pipecloud.models import Project, AccessRole
from pipecloud.services.rbac import permissions_for, permissions_by_project
from .models import AccountRole, PresetRole
from .context import Context
from . import preset_roles, directory, files
from .role_access import allows


class PresetAdministratorTests(TransactionTestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('root-admin')
        self.user = get_user_model().objects.create_user('daily-admin')
        self.role = preset_roles.ensure()
        AccountRole.objects.create(user=self.user, role=self.role)
        self.project = Project.objects.create(project_name='Application')

    def test_idempotent_preset_covers_current_and_future_apps_without_superuser(self):
        self.assertEqual(preset_roles.ensure().pk, self.role.pk)
        self.assertTrue(self.role.builtin)
        self.assertFalse(self.user.is_superuser)
        later = Project.objects.create(project_name='Later application')
        self.assertEqual(set(permissions_by_project(self.user)), {self.project.pk,later.pk})
        for project in (self.project, later):
            self.assertTrue(allows(self.user, project, 'form.record.edit', whole=True))
            self.assertFalse(allows(self.user, project, 'project.delete', whole=True))
            self.assertTrue(allows(self.user, project, 'form.design', whole=True))
            self.assertTrue(allows(self.user, project, 'form.ai', whole=True))
            self.assertTrue(allows(self.user, project, 'pipecloud.configure', whole=True))
            for code in ('form.delete', 'files.delete', 'directory.delete'):
                self.assertNotIn(code, permissions_for(self.user, project))
            self.assertNotIn('form.record.delete', permissions_for(self.user,project))
        self.user.is_active=False;self.user.save()
        self.assertFalse(allows(self.user,self.project,'project.view'))

    def test_global_directory_edit_allowed_but_delete_and_escalation_denied(self):
        ctx = Context(self.user,None)
        department = directory.save_department(ctx, {'code':'engineering','name':'Engineering'})
        with self.assertRaises(PermissionDenied): directory.delete_department(ctx, department.pk, department.revision)
        item=directory.save_dictionary(ctx, {'code':'units','name':'Units','items':[{'key':'m','label':'Metres'}]})
        with self.assertRaises(PermissionDenied): directory.save_dictionary(ctx,{'revision':item.revision},item.pk,delete=True)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get('/api/pipecloud/accounts/roles/').status_code,403)
        self.assertEqual(self.client.post('/api/pipecloud/accounts/users/', {}, content_type='application/json').status_code,403)
        self.assertEqual(self.client.patch('/api/pipecloud/platform/files/retention/',{'days':1,'revision':1},content_type='application/json').status_code,403)
        self.client.force_login(self.admin)
        response=self.client.post('/api/pipecloud/accounts/roles/',{'id':self.role.pk,'name':'Changed preset','permissions':['project.delete','directory.delete'],'all_applications':True,'applications':[]},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertIn('project.delete',permissions_for(self.user,self.project))
        self.assertTrue(preset_roles.global_allows(self.user,'directory.delete'))
        preset_roles.ensure()
        self.role.refresh_from_db()
        self.assertEqual(self.role.name,'Changed preset')
        self.assertNotIn('form.record.edit',self.role.permissions)

    def test_preset_never_reuses_existing_named_role(self):
        PresetRole.objects.all().delete()
        original=self.role
        new=preset_roles.ensure()
        self.assertNotEqual(new.pk,original.pk)
        self.assertNotEqual(new.name,original.name)

    def test_file_delete_permission_can_be_added_to_preset(self):
        with TemporaryDirectory() as root, override_settings(PRIVATE_MEDIA_ROOT=root):
            ctx=Context(self.user,self.project)
            item=files.upload(ctx,SimpleUploadedFile('daily.txt',b'content'))
            self.assertFalse(files.listing(ctx)['files'][0]['capabilities']['can_delete'])
            with self.assertRaises(PermissionDenied): files.change_deleted(ctx,item['id'],item['revision'])
            self.role.permissions.append('files.delete');self.role.save()
            self.assertTrue(files.listing(ctx)['files'][0]['capabilities']['can_delete'])
            files.change_deleted(ctx,item['id'],item['revision'])

    def test_roles_combine_without_hidden_preset_restrictions(self):
        from .models import RoleApplicationAccess
        role=AccessRole.objects.create(name='Extra permission',permissions=['project.delete','form.delete','directory.delete'])
        RoleApplicationAccess.objects.create(role=role,project=self.project,all_forms=True)
        AccountRole.objects.create(user=self.user,role=role)
        self.assertIn('project.delete',permissions_for(self.user,self.project))
        self.assertTrue(allows(self.user,self.project,'form.delete'))
        self.assertTrue(preset_roles.global_allows(self.user,'directory.delete'))

    def test_preset_scope_is_editable_and_not_reinitialized(self):
        from .role_access import save_scopes
        save_scopes(self.role,[],all_applications=False)
        preset_roles.ensure()
        self.assertEqual(permissions_by_project(self.user),{})

    def test_default_role_can_be_changed_but_never_missing(self):
        from .role_access import default_role,set_default_role
        from .models import RegistrationPolicy
        from django.core.exceptions import ValidationError
        original=default_role()
        custom=AccessRole.objects.create(name='New joiner',permissions=['project.view'])
        set_default_role(custom.pk,original.pk)
        self.assertEqual(default_role().pk,custom.pk)
        with self.assertRaises(ValidationError):set_default_role(None,custom.pk)
        with self.assertRaises(ValidationError):set_default_role(original.pk,original.pk)
        self.assertEqual(RegistrationPolicy.objects.get(pk=1).default_role_id,custom.pk)
        self.client.force_login(self.admin)
        response=self.client.post('/api/pipecloud/accounts/users/',{'username':'fresh-user','password':'Unique-strong-password-89256'},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(AccountRole.objects.get(user__username='fresh-user').role_id,custom.pk)
        self.assertEqual(AccountRole.objects.get(user=self.user).role_id,self.role.pk)
        self.client.logout()
        response=self.client.post('/api/pipecloud/accounts/register/',{'username':'registered-user','password':'Unique-strong-password-89257','passwordConfirm':'Unique-strong-password-89257'},content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(AccountRole.objects.get(user__username='registered-user').role_id,custom.pk)

    def test_design_create_edit_preserves_data_and_delete_is_denied(self):
        from pipecloud.services import business_tables as forms, business_table_storage as storage
        from .record_context import mutation
        from .record_lifecycle import delete
        fields = [{'key':'code','label':'Code','type':'text','unique':True,'required':True},
                  {'key':'note','label':'Note','type':'text','unique':False,'required':False}]
        table = None
        try:
            with mutation(self.user, self.project):
                table = forms.save_definition(self.project, {'name':'Designed', 'fields':fields})
                row = forms.save_row(self.project, table.pk, {'schemaRevision':1,'values':{'code':'KEEP','note':'Stored'}})
                edited = [{**field,'layout':{'span':6}} for field in fields]
                table = forms.save_definition(self.project, {'name':'Renamed','fields':edited,'revision':1},table.pk)
                with self.assertRaises(forms.TableError):
                    forms.save_definition(self.project, {'name':'Renamed','fields':edited[:1],'revision':2},table.pk)
                with self.assertRaises(PermissionDenied):
                    forms.delete_definition(self.project, table.pk, table.revision)
                with self.assertRaises(PermissionDenied):
                    delete(self.project,self.user,table.pk,row.pk,row.revision)
                row.refresh_from_db()
                self.assertEqual(row.values, {'code':'KEEP','note':'Stored'})
        finally:
            if table: storage.drop_table(table)

    def test_upgrade_only_changes_legacy_defaults_and_is_idempotent(self):
        from importlib import import_module
        from types import SimpleNamespace
        from django.apps import apps
        from django.db import connection
        migration = import_module('platform_core.migrations.0032_administrator_design_permissions')
        self.role.permissions = migration.LEGACY_PERMISSIONS[:]
        self.role.save()
        editor = SimpleNamespace(connection=connection)
        migration.upgrade_default_permissions(apps, editor)
        self.role.refresh_from_db()
        expected = set(migration.LEGACY_PERMISSIONS + migration.DESIGN_PERMISSIONS)
        self.assertEqual(set(self.role.permissions), expected)
        migration.upgrade_default_permissions(apps, editor)
        self.role.refresh_from_db()
        self.assertEqual(len(self.role.permissions), len(expected))
        self.role.permissions = ['project.view','form.view']
        self.role.save()
        migration.upgrade_default_permissions(apps, editor)
        self.role.refresh_from_db()
        self.assertEqual(self.role.permissions, ['project.view','form.view'])
