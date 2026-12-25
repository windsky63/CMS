from copy import deepcopy
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models.deletion import ProtectedError
from django.test import SimpleTestCase, TransactionTestCase
from pipecloud.models import Project, BusinessTable, AccessRole, UserProjectRole
from pipecloud.services import business_tables as forms, business_table_storage as storage
from . import services
from .models import BindingAudit
from unittest.mock import patch


class PipeCloudNavigationTests(SimpleTestCase):
    def test_initialization_filters_reach_both_summary_action_lists(self):
        from types import SimpleNamespace
        from .business_views import navigation
        with patch('plugins.pipecloud.business_views.config', return_value={'values': {'bindings': {}}}):
            payload = navigation(SimpleNamespace(pk=1), None)
        action = next(item for item in payload['actions'] if item['key'] == 'prefab-weld-library')
        filters = action.get('initializationFilters', [])
        self.assertEqual([item['key'] for item in filters], [
            'prefabWeldArea', 'prefabMaterialType', 'autoJointType',
            'autoWallThickness', 'autoDiameter', 'autoSegmentNo',
        ])
        self.assertTrue(all(item['defaultEnabled'] for item in filters))
        module = next(item for item in payload['modules'] if item['key'] == 'initialization')
        self.assertEqual(module['actions'][0]['initializationFilters'], filters)
        self.assertTrue(action['available'])


class PipeCloudFormTests(TransactionTestCase):
    register_instance = True

    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('pipeadmin', '', 'test-password-584372')
        self.project = Project.objects.create(project_name='管道施工')
        self.other = Project.objects.create(project_name='其他应用')
        from platform_core.models import ApplicationPlugin as ApplicationInstance
        ApplicationInstance.objects.create(project=self.other, plugin_id='pipecloud', initialized_version=3)
        if self.register_instance:
            ApplicationInstance.objects.create(project=self.project, plugin_id='pipecloud', initialized_version=3)

    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def create(self, role, project=None):
        project = project or self.project
        state = services.config(project, self.admin)
        return services.create_form(project, self.admin, role, {'revision': state['revision']})

    def save(self, role, values, **extra):
        repo = services.Repository(self.project, self.admin, role)
        return services.save_records(self.project, self.admin, role, {
            'schemaRevision': repo.table.revision, 'records': [{'values': values, **extra}]})[0]

    def test_all_standard_forms_use_erp_storage_and_repeat_is_safe(self):
        for role in services.templates():
            table = self.create(role)
            self.assertEqual(table.project_id, self.project.pk)
            forms.validate_fields(self.project, table.fields, table)
            self.assertEqual(self.create(role).pk, table.pk)
        self.assertEqual(BusinessTable.objects.count(), 45)
        self.assertEqual(BindingAudit.objects.count(), 45)

    def test_existing_form_mapping_and_stale_configuration(self):
        role = 'WeldCommonData'
        fields = deepcopy(services.role_spec(role)['fields'])
        for field in fields:
            field['key'] = 'mapped_' + field['key']
        table = forms.save_definition(self.project, {'name': '现有焊口表', 'fields': fields})
        mapping = {f['key']: 'mapped_' + f['key'] for f in services.role_spec(role)['fields']}
        body = {'revision': 0, 'table_id': table.pk, 'fields': mapping}
        services.bind(self.project, self.admin, role, body)
        with self.assertRaises(ValidationError):
            services.bind(self.project, self.admin, role, body)
        row = self.save(role, {'library_seq': 'W-001'})
        self.assertEqual(row['values']['mapped_library_seq'], 'W-001')
        self.assertEqual(services.Repository(self.project, self.admin, role).rows()[0]['values']['library_seq'], 'W-001')

    def test_cross_application_binding_and_access_denied(self):
        table = self.create('WeldCommonData', self.other)
        fields = {f['key']: f['key'] for f in table.fields}
        with self.assertRaises(BusinessTable.DoesNotExist):
            services.bind(self.project, self.admin, 'WeldCommonData', {'revision': 0, 'table_id': table.pk, 'fields': fields})
        user = get_user_model().objects.create_user('outsider')
        with self.assertRaises(PermissionDenied):
            services.config(self.project, user)
        self.client.force_login(user)
        self.assertEqual(self.client.get(f'/api/pipecloud/pipecloud/?project_id={self.project.pk}').status_code, 403)

    def test_project_business_forms_cannot_be_shared(self):
        from platform_core.form_access import set_share
        from platform_core.models import FormShare
        table = self.create('WeldCommonData')
        with self.assertRaisesMessage(ValidationError, '按项目隔离'):
            set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 0})
        self.assertFalse(FormShare.objects.filter(table=table).exists())

    def test_shared_master_form_cannot_be_rebound_as_project_business_data(self):
        from platform_core.form_access import set_share
        table = forms.save_definition(self.other, {'name': '基础资料', 'fields': deepcopy(services.role_spec('WeldCommonData')['fields'])})
        set_share(self.other, self.admin, table.pk, {'project_id': self.project.pk, 'mode': 'read', 'revision': 0})
        with self.assertRaisesMessage(ValidationError, '当前项目'):
            services.bind(self.project, self.admin, 'WeldCommonData', {'revision': 0, 'table_id': table.pk,
                          'fields': {field['key']: field['key'] for field in table.fields}})

    def test_private_business_scope_survives_plugin_disable_and_old_grants(self):
        from platform_core.form_access import accessible, resolve, set_share
        from platform_core.models import FormShare
        from platform_core.registry import installed
        from django.test import override_settings
        table = self.create('WeldCommonData')
        FormShare.objects.create(table=table, project=self.other, actor=self.admin, mode='write')
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try:
                self.assertFalse(accessible(self.other).filter(pk=table.pk).exists())
                with self.assertRaises(BusinessTable.DoesNotExist): resolve(self.other, table.pk)
                set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'none', 'revision': 1})
            finally:
                installed.cache_clear()

    def test_shared_master_data_is_not_silently_promoted_to_private_business_form(self):
        from platform_core.form_access import set_share, resolve
        table = forms.save_definition(self.project, {'name': '公共材料资料', 'fields': deepcopy(services.role_spec('WeldCommonData')['fields'])})
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'read', 'revision': 0})
        with self.assertRaisesMessage(ValidationError, '撤销共享'):
            services.bind(self.project, self.admin, 'WeldCommonData', {'revision': 0, 'table_id': table.pk,
                          'fields': {field['key']: field['key'] for field in table.fields}})
        self.assertEqual(resolve(self.other, table.pk).pk, table.pk)

    def test_batch_rollback_and_optimistic_conflict(self):
        table = self.create('WeldCommonData')
        with self.assertRaises(forms.TableError):
            services.save_records(self.project, self.admin, 'WeldCommonData', {'schemaRevision': table.revision, 'records': [
                {'values': {'record_key': 'same', 'library_seq': 'W-1'}},
                {'values': {'record_key': 'same', 'library_seq': 'W-2'}},
            ]})
        self.assertFalse(table.rows.exists())
        self.assertFalse(storage.table_model(table).objects.exists())
        row = self.save('WeldCommonData', {'library_seq': 'W-1'})
        with self.assertRaises(forms.TableError):
            self.save('WeldCommonData', {'material': '更新'}, id=row['id'], revision=0)
        updated = self.save('WeldCommonData', {'material': '更新'}, id=row['id'], revision=row['revision'])
        self.assertEqual(updated['values']['library_seq'], 'W-1')

    def test_binding_protects_table_and_nonempty_mapping(self):
        table = self.create('WeldCommonData')
        self.save('WeldCommonData', {'library_seq': 'W-1'})
        with self.assertRaises(ProtectedError):
            table.delete()
        replacement = forms.save_definition(self.project, {'name': '替换表', 'fields': deepcopy(table.fields)})
        with self.assertRaises(ValidationError):
            services.bind(self.project, self.admin, 'WeldCommonData', {'revision': 1, 'table_id': replacement.pk, 'fields': {f['key']: f['key'] for f in replacement.fields}})

    def test_reference_is_enforced_by_erp_forms_even_outside_plugin(self):
        self.create('DataSourceFile')
        self.create('WeldCommonData')
        table = self.create('InitializationWeldRow')
        with self.assertRaises(forms.TableError):
            forms.save_row(self.project, table.pk, {'schemaRevision': table.revision, 'values': {
                'record_key': 'W-1', 'library_seq': 'W-1', 'source_file': 'missing', 'row_index': 1}})

    def test_record_permission_required_even_with_plugin_permission(self):
        self.create('WeldCommonData')
        user = get_user_model().objects.create_user('reader')
        role = AccessRole.objects.create(name='施工只读', permissions=['project.view', 'form.view', 'pipecloud.view', 'pipecloud.run'])
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        repo = services.Repository(self.project, user, 'WeldCommonData')
        self.assertEqual(repo.rows(), [])
        with self.assertRaises(PermissionDenied):
            services.save_records(self.project, user, 'WeldCommonData', {'schemaRevision': repo.table.revision, 'records': [{'values': {'library_seq': 'W-1'}}]})

    def test_calculation_reads_erp_rows_without_creating_inventory(self):
        from .calculations import calculate
        self.create('DataSourceFile')
        source = self.save('DataSourceFile', {'record_key': 'source-1', 'source_type': 'arrival', 'source_key': 'arrival-1',
                                            'display_name': '到货单', 'relative_path': 'arrival-1.xlsx'})
        table = self.create('ArrivalMaterialRow')
        self.save('ArrivalMaterialRow', {'source_file': source['values']['record_key'], 'material_code_ncc': 'PIPE-1',
                  'shipment_qty': '8', 'actual_arrival_qty': '8', 'pipe_count': '2', 'unit': '米', 'name': '管子', 'material_category': '直管'})
        result = calculate(self.project, self.admin, {'operation': 'pipe-library', 'inputs': ['ArrivalMaterialRow']})
        self.assertTrue(result['preview_only'])
        self.assertEqual(len(result['rows']), 2)
        self.assertEqual(result['rows'][0]['库存数量（米）'], 4)
        self.assertEqual(table.rows.count(), 1)
        self.assertFalse(BusinessTable.objects.filter(name__contains='管子材料库').exists())

    def test_calculation_rejects_unbound_inputs_and_bad_parameters(self):
        from .calculations import calculate
        with self.assertRaises(ValidationError):
            calculate(self.project, self.admin, {'operation': 'pipe-library', 'inputs': ['ArrivalMaterialRow']})
        with self.assertRaises(ValidationError):
            calculate(self.project, self.admin, {'operation': '__import__', 'inputs': []})

    def test_native_types_and_nonnegative_business_constraint(self):
        table = self.create('DataSourceFile')
        fields = {f['key']: f for f in table.fields}
        self.assertEqual(fields['sheet_names']['type'], 'json')
        self.assertFalse(any(f.get('control') for role in services.templates().values() for f in role['fields']))
        row = self.save('DataSourceFile', {'record_key': 'source-1', 'source_type': 'arrival', 'source_key': 'file-1',
                        'display_name': '到货单', 'relative_path': 'arrival.xlsx', 'sheet_names': ['到货']})
        self.assertEqual(row['values']['sheet_names'], ['到货'])
        table = self.create('ProjectSchedulePolicy')
        self.assertEqual(next(f for f in table.fields if f['key'] == 'orders_per_day')['type'], 'integer')
        with self.assertRaisesMessage(ValidationError, '非负整数'):
            forms.save_row(self.project, table.pk, {'schemaRevision': table.revision,
                           'values': {'record_key': 'limits', 'orders_per_day': -1}})
        self.assertFalse(table.rows.exists())

    def test_sequence_belongs_to_current_app_and_rejects_stale_edits(self):
        self.create('ProjectConstraint')
        self.create('ProjectConstraint', self.other)
        self.client.force_login(self.admin)
        url = '/api/pipecloud/pipecloud/constraints/?project_id='
        first, second = url + str(self.project.pk), url + str(self.other.pk)
        body = {'sequence': 'welding_before_coating', 'revision': 0}
        saved = self.client.post(first, body, content_type='application/json')
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(saved.json()['sequence'], body['sequence'])
        self.assertEqual(self.client.post(first, body, content_type='application/json').status_code, 400)
        self.assertEqual(self.client.get(second).json()['sequence'], 'coating_before_welding')
        self.assertEqual(self.client.get(second).json()['revision'], 0)

    def test_existing_text_json_binding_keeps_its_storage_and_validation(self):
        fields = deepcopy(services.role_spec('DataSourceFile')['fields'])
        for field in fields:
            if field['type'] == 'json':
                field.update(type='text', control='pipecloud.json')
        table = forms.save_definition(self.project, {'name': '原有文件表', 'fields': fields})
        services.bind(self.project, self.admin, 'DataSourceFile', {'revision': 0, 'table_id': table.pk,
                      'fields': {field['key']: field['key'] for field in fields}})
        values = {'record_key': 'source-1', 'source_type': 'arrival', 'source_key': 'file-1',
                  'display_name': '到货单', 'relative_path': 'arrival.xlsx', 'sheet_names': 'not JSON'}
        with self.assertRaises(forms.TableError):
            forms.save_row(self.project, table.pk, {'schemaRevision': table.revision, 'values': values})
        values['sheet_names'] = '["到货"]'
        row = forms.save_row(self.project, table.pk, {'schemaRevision': table.revision, 'values': values})
        self.assertEqual(services.Repository(self.project, self.admin, 'DataSourceFile').rows()[0]['values']['sheet_names'], ['到货'])
        self.assertTrue(storage.table_model(table).objects.filter(pk=row.pk).exists())
        from .controls import integer_value, datetime_value
        with self.assertRaises(ValueError):
            integer_value('1.5')
        with self.assertRaises(ValueError):
            datetime_value('not a date')

    def test_ordinary_erp_write_runs_pipecloud_business_validation(self):
        table=self.create('WeldCommonData')
        with self.assertRaises(ValidationError):
            forms.save_row(self.project,table.pk,{'schemaRevision':table.revision,'values':{'record_key':'too-long','library_seq':'W'*121}})
        self.client.force_login(self.admin)
        url=f'/api/pipecloud/business-tables/{table.pk}/rows/?project_id={self.project.pk}'
        response=self.client.post(url,{'schemaRevision':table.revision,'values':{'record_key':'too-long','library_seq':'W'*121}},content_type='application/json')
        self.assertEqual(response.status_code,400)
        self.assertFalse(table.rows.exists())

    def test_explicit_shared_form_read_write_and_revocation(self):
        from platform_core.form_access import set_share
        table = forms.save_definition(self.project, {'name': '材料基础资料', 'fields': [
            {'key': 'record_key', 'label': '记录标识', 'type': 'text', 'required': True, 'unique': True},
            {'key': 'code', 'label': '材料编码', 'type': 'text', 'required': True, 'unique': True}]})
        body = {'project_id': self.other.pk, 'mode': 'read', 'revision': 0}
        set_share(self.project, self.admin, table.pk, body)
        self.client.force_login(self.admin)
        url = f'/api/pipecloud/business-tables/{table.pk}/rows/?project_id={self.other.pk}'
        self.assertEqual(self.client.get(url).status_code, 200)
        payload = {'schemaRevision': table.revision, 'values': {'record_key': 'shared-1', 'code': 'M-1'}}
        self.assertEqual(self.client.post(url, payload, content_type='application/json').status_code, 403)
        set_share(self.project, self.admin, table.pk, {**body, 'mode': 'write', 'revision': 1})
        self.assertEqual(self.client.post(url, payload, content_type='application/json').status_code, 200)
        self.assertEqual(table.rows.first().values['code'], 'M-1')
        self.assertEqual(self.client.post(url, {'schemaRevision': table.revision, 'values': {'record_key': 'shared-2', 'code': 'M-2'}}, content_type='application/json').status_code, 200)
        third = Project.objects.create(project_name='第三个应用')
        set_share(self.project, self.admin, table.pk, {'project_id': third.pk, 'mode': 'read', 'revision': 0})
        self.assertEqual(forms.catalog(self.project)['tables'][0]['rowCount'], 2)
        with self.assertRaises(ValidationError):
            set_share(self.project, self.admin, table.pk, {**body, 'revision': 1})
        set_share(self.project, self.admin, table.pk, {**body, 'mode': 'none', 'revision': 2})
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_consumer_cannot_design_or_delete_shared_form(self):
        from platform_core.form_access import set_share
        table = forms.save_definition(self.project, {'name': '共享规格资料', 'fields': [
            {'key': 'code', 'label': '规格编码', 'type': 'text', 'required': True, 'unique': True}]})
        set_share(self.project, self.admin, table.pk, {'project_id': self.other.pk, 'mode': 'write', 'revision': 0})
        self.client.force_login(self.admin)
        url = f'/api/pipecloud/business-tables/{table.pk}/?project_id={self.other.pk}'
        self.assertEqual(self.client.delete(url, {'revision': table.revision}, content_type='application/json').status_code, 400)
        self.assertEqual(self.client.patch(url, {'name': '覆盖', 'revision': table.revision, 'fields': table.fields}, content_type='application/json').status_code, 400)
        table.refresh_from_db()
        self.assertNotEqual(table.name, '覆盖')

    def test_sharing_requires_authority_in_both_applications(self):
        from platform_core.form_access import set_share
        table = self.create('WeldCommonData')
        user = get_user_model().objects.create_user('owner_only')
        role = AccessRole.objects.create(name='表单管理', permissions=['form.design', 'project.edit'])
        UserProjectRole.objects.create(user=user, project=self.project, role=role)
        with self.assertRaises(PermissionDenied):
            set_share(self.project, user, table.pk, {'project_id': self.other.pk, 'mode': 'write', 'revision': 0})

    def test_original_ui_reads_bound_erp_rows_and_keeps_erp_authentication(self):
        self.create('DataSourceFile')
        self.create('WeldCommonData')
        self.create('InitializationWeldRow')
        source = self.save('DataSourceFile', {'record_key': 'file-1', 'source_type': 'initialization', 'source_key': 'welds', 'display_name': '焊口', 'relative_path': 'welds.xlsx'})
        self.save('InitializationWeldRow', {'source_file': 'file-1', 'library_seq': 'W-1', 'unit': 'U1', 'diameter': '8'})
        self.client.force_login(self.admin)
        prefix = '/api/pipecloud/pipecloud/business/'
        response = self.client.get(f'{prefix}libraries/initialization-weld-library/?project_id={self.project.pk}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['total'], 1)
        self.assertEqual(response.json()['rows'][0]['库序号'], 'W-1')
        stats = self.client.get(f'{prefix}initialization/stats/?project_id={self.project.pk}').json()
        self.assertEqual(stats['totalDiameter'], 8)
        self.assertEqual(stats['totalWeldCount'], 1)
        status = self.client.get(f'{prefix}summary/?project_id={self.project.pk}').json()
        self.assertTrue(status['hasInitializationData'])
        self.assertEqual(self.client.get(f'{prefix}accounts/users/').status_code, 404)
        self.assertEqual(self.client.post(f'{prefix}run/future-schedule/?project_id={self.project.pk}', {}, content_type='application/json').status_code, 404)


class PipeCloudInitializationTests(TransactionTestCase):
    register_instance = False
    setUp = PipeCloudFormTests.setUp
    create = PipeCloudFormTests.create
    save = PipeCloudFormTests.save

    def tearDown(self):
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        super().tearDown()

    def test_first_enable_creates_all_forms_and_reenable_preserves_records(self):
        from platform_core.applications import ensure_applications
        from platform_core.application_features import enable_application_plugin
        from platform_core.models import ApplicationPlugin as PluginApplication
        from platform_core.registry import installed
        from platform_core.lifecycle import preflight
        from django.test import override_settings
        PluginApplication.objects.create(plugin_id='pipecloud', project=self.project)
        enable_application_plugin(self.project, self.admin, 'pipecloud')
        app = PluginApplication.objects.get(plugin_id='pipecloud', project=self.project)
        self.assertEqual(app.initialized_version, next(plugin.application_init_version for plugin in installed() if plugin.id == 'pipecloud'))
        bindings = services.config(self.project, self.admin)['values']['bindings']
        self.assertEqual(len(bindings), 45)
        for role, binding in bindings.items(): services.check_table(self.project, role, binding)
        self.assertEqual(BindingAudit.objects.filter(actor__isnull=True).count(), 45)
        row = self.save('WeldCommonData', {'library_seq': 'KEEP-1'})
        self.assertTrue(preflight(['listing'], require_build=False)['restart_required'])
        with override_settings(ERP_ENABLED_PLUGINS=('listing',)):
            installed.cache_clear()
            try: ensure_applications()
            finally: installed.cache_clear()
        enable_application_plugin(self.project, self.admin, 'pipecloud')
        self.assertEqual(services.config(self.project, self.admin)['values']['bindings'], bindings)
        self.assertEqual(BindingAudit.objects.count(), 45)
        self.assertEqual(services.Repository(self.project, self.admin, 'WeldCommonData').rows()[0]['id'], row['id'])

    def test_interrupted_initialization_resumes_without_duplicate_tables(self):
        from platform_core.applications import ensure_applications
        from platform_core.application_features import enable_application_plugin
        from platform_core.models import ApplicationPlugin as PluginApplication
        from . import bootstrap
        PluginApplication.objects.create(plugin_id='pipecloud', project=self.project)
        original = bootstrap.standard_table
        calls = []
        def interrupt(project, role):
            calls.append(role)
            if len(calls) == 4: raise RuntimeError('simulated interruption')
            return original(project, role)
        with patch('plugins.pipecloud.bootstrap.standard_table', side_effect=interrupt):
            with self.assertLogs('platform_core.applications', level='ERROR'), self.assertRaises(ValidationError):
                enable_application_plugin(self.project, self.admin, 'pipecloud')
        self.assertEqual(PluginApplication.objects.get(plugin_id='pipecloud', project=self.project).initialized_version, 0)
        before = dict(BusinessTable.objects.filter(project=self.project).values_list('name', 'id'))
        self.assertEqual(len(before), 3)
        enable_application_plugin(self.project, self.admin, 'pipecloud')
        self.assertEqual(BusinessTable.objects.filter(project=self.project).count(), 45)
        for name, pk in before.items(): self.assertEqual(BusinessTable.objects.get(project=self.project, name=name).pk, pk)
        self.assertEqual(BindingAudit.objects.count(), 45)

    def test_legacy_shared_business_binding_is_not_silently_copied_or_rebound(self):
        from platform_core.applications import ensure_applications
        from platform_core.application_features import enable_application_plugin
        from platform_core.models import ApplicationPlugin as PluginApplication, FormShare
        from .models import Workspace, FormBinding
        PluginApplication.objects.create(plugin_id='pipecloud', project=self.project)
        table = self.create('WeldCommonData', self.other)
        # Simulate metadata saved by an older version; the new public API rejects it.
        FormShare.objects.create(table=table, project=self.project, mode='write', actor=self.admin)
        workspace = Workspace.objects.create(project=self.project)
        FormBinding.objects.create(workspace=workspace, role='WeldCommonData', table=table,
                                   fields={f['key']: f['key'] for f in table.fields})
        with self.assertLogs('platform_core.applications', level='ERROR'), self.assertRaises(ValidationError):
            enable_application_plugin(self.project, self.admin, 'pipecloud')
        bindings = {b.role: {'table_id': b.table_id, 'fields': b.fields} for b in FormBinding.objects.filter(workspace__project=self.project)}
        self.assertEqual(bindings['WeldCommonData']['table_id'], table.pk)
        self.assertFalse(BusinessTable.objects.filter(project=self.project, name=table.name).exists())
        self.assertEqual(PluginApplication.objects.get(plugin_id='pipecloud', project=self.project).initialized_version, 0)
        with self.assertRaises((PermissionDenied, BusinessTable.DoesNotExist)):
            services.Repository(self.project, self.admin, 'WeldCommonData')

    def test_deployment_does_not_implicitly_upgrade_application_extensions(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from django.test import override_settings
        from platform_core.models import ApplicationPlugin as PluginApplication
        from platform_core.registry import discover, installed, field_control
        from platform_core.lifecycle import propose, apply
        PluginApplication.objects.create(plugin_id='pipecloud', project=self.project, initialized_version=1)
        with TemporaryDirectory() as folder:
            state = Path(folder) / 'state.json'
            artifact = Path(folder) / 'plugins.json'
            state.write_text(json.dumps({'enabled': ['listing']}), encoding='utf-8')
            artifact.write_text(json.dumps({'apiVersion': 1, 'plugins': [
                {'id': p.id, 'version': p.version, 'apiVersion': p.api_version, 'requires': p.requires,
                 'fieldControls': [{'id': key, 'baseType': value['base_type']} for key, value in p.field_controls.items()]}
                for p in discover().values()]}), encoding='utf-8')
            with override_settings(ERP_ENABLED_PLUGINS=None, ERP_PLUGIN_STATE_FILE=state, ERP_FRONTEND_PLUGIN_ARTIFACT=artifact):
                installed.cache_clear()
                try:
                    self.assertIsNone(field_control('pipecloud.json'))
                    plan = propose(['listing', 'dashboard', 'pcf_idf', 'pipecloud'], self.admin)
                    apply(plan.pk)
                    self.assertEqual(BusinessTable.objects.filter(project=self.project).count(), 0)
                    self.assertEqual(PluginApplication.objects.get(plugin_id='pipecloud', project=self.project).initialized_version, 1)
                    self.assertIsNone(field_control('pipecloud.json'))
                finally:
                    installed.cache_clear()
