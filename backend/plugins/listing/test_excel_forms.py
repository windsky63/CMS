from io import BytesIO
from tempfile import TemporaryDirectory
from datetime import date
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase
from openpyxl import Workbook
from pipecloud.models import Project, BusinessTable, ApplicationMenu, AccessRole, UserProjectRole
from pipecloud.services import business_table_storage as storage
from platform_core import jobs


class ExcelFormTests(TransactionTestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser('excel_admin', '', 'Test-password-383749')
        self.app = Project.objects.create(project_name='Excel application')
        self.other = Project.objects.create(project_name='Other application')
        ApplicationMenu.objects.create(project=self.app, nodes=[{'id': 'parent', 'kind': 'group', 'name': 'Parent', 'children': []}])
        self.client.force_login(self.admin)

    def tearDown(self):
        for table in BusinessTable.objects.all(): storage.drop_table(table)
        super().tearDown()

    def url(self, suffix=''):
        return f'/api/pipecloud/projects/{self.app.pk}/excel-forms/{suffix}'

    def book(self, rows=None):
        book = Workbook(); sheet = book.active; sheet.title = 'Data'
        for row in rows or [['编号', '数量', '日期', '是否完成'], ['001', 2, date(2026, 12, 1), True], ['002', 3, date(2026, 12, 2), False]]:
            sheet.append(row)
        book.create_sheet('Second'); content = BytesIO(); book.save(content)
        return SimpleUploadedFile('forms.xlsx', content.getvalue())

    def preview(self, rows=None):
        response = self.client.post(self.url(), {'file': self.book(rows)})
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def confirm(self, plan, **changes):
        options = {'name': 'Imported form', 'fields': plan['fields'], 'import_data': True, 'parent_id': 'parent', **changes}
        return self.client.post(self.url(f'{plan["id"]}/confirm/'), options, content_type='application/json')

    def execute(self):
        job = jobs.claim(); self.assertIsNotNone(job)
        jobs.execute(job.pk, job.lease_token)
        job.refresh_from_db()
        return job

    def test_preview_infers_types_and_preserves_identifier_without_creating_tables(self):
        plan = self.preview()
        self.assertEqual(plan['sheets'], ['Data', 'Second'])
        self.assertEqual([field['type'] for field in plan['fields'][1:]], ['text', 'integer', 'date', 'boolean'])
        self.assertEqual(plan['sample'][0][0], '001')
        self.assertEqual(plan['total'], 2)
        self.assertFalse(BusinessTable.objects.filter(project=self.app).exists())

    def test_confirm_creates_form_records_and_menu_once(self):
        plan = self.preview()
        response = self.confirm(plan)
        self.assertEqual(response.status_code, 200, response.content)
        job = self.execute()
        self.assertEqual(job.status, 'succeeded', job.error)
        table = BusinessTable.objects.get(pk=job.result['table_id'])
        self.assertEqual(table.rows.count(), 2)
        self.assertEqual(table.rows.order_by('pk').first().values['column_1'], '001')
        self.assertEqual(table.rows.order_by('pk').first().values['column_4'], True)
        menu = ApplicationMenu.objects.get(project=self.app)
        self.assertEqual(menu.nodes[0]['children'][0]['table_id'], table.pk)
        again = self.confirm(plan)
        self.assertEqual(again.status_code, 200, again.content)
        self.assertEqual(again.json()['table_id'], table.pk)
        self.assertEqual(BusinessTable.objects.filter(project=self.app).count(), 1)

    def test_structure_only_and_edited_types_are_supported(self):
        plan = self.preview()
        fields = plan['fields']; fields[2]['type'] = 'number'
        response = self.confirm(plan, import_data=False, fields=fields)
        self.assertEqual(response.status_code, 200, response.content)
        job = self.execute()
        self.assertEqual(job.status, 'succeeded', job.error)
        table = BusinessTable.objects.get(pk=job.result['table_id'])
        self.assertFalse(table.rows.exists())
        self.assertEqual(table.fields[2]['type'], 'number')

    def test_bad_types_and_formulas_fail_before_creating_form(self):
        plan = self.preview([['名称'], ['abc']]); plan['fields'][1]['type'] = 'integer'
        self.assertEqual(self.confirm(plan).status_code, 400)
        self.assertFalse(BusinessTable.objects.filter(project=self.app).exists())
        response = self.client.post(self.url(), {'file': self.book([['计算'], ['=1+1']])})
        self.assertEqual(response.status_code, 400)

    def test_plan_belongs_to_actor_and_requires_full_application_design_scope(self):
        plan = self.preview()
        member = get_user_model().objects.create_user('excel_member')
        role = AccessRole.objects.create(name='View only', permissions=['project.view', 'project.edit', 'form.view'])
        UserProjectRole.objects.create(user=member, project=self.app, role=role)
        self.client.force_login(member)
        self.assertEqual(self.client.post(self.url(), {'file': self.book()}).status_code, 403)
        self.assertEqual(self.confirm(plan).status_code, 403)

    def test_failed_record_import_rolls_back_rows_and_retry_reuses_created_form(self):
        plan = self.preview(); self.assertEqual(self.confirm(plan).status_code, 200)
        with patch('platform_core.data.write', side_effect=ValueError('temporary import failure')):
            job = self.execute()
        self.assertEqual(job.status, 'failed')
        table = BusinessTable.objects.get(project=self.app)
        self.assertFalse(table.rows.exists())
        self.assertEqual(self.confirm(plan).status_code, 200)
        job = self.execute()
        self.assertEqual(job.status, 'succeeded', job.error)
        self.assertEqual(BusinessTable.objects.get(project=self.app).pk, table.pk)
        self.assertEqual(table.rows.count(), 2)

    def test_runtime_revocation_prevents_creation(self):
        member = get_user_model().objects.create_user('excel_designer')
        role = AccessRole.objects.create(name='Designer', permissions=['project.view', 'project.edit', 'form.view', 'form.design', 'form.record.create'])
        UserProjectRole.objects.create(user=member, project=self.app, role=role)
        self.client.force_login(member)
        plan = self.preview(); self.assertEqual(self.confirm(plan).status_code, 200)
        role.permissions = ['project.view']; role.save()
        job = self.execute()
        self.assertEqual(job.status, 'failed')
        self.assertFalse(BusinessTable.objects.filter(project=self.app).exists())

    def test_actor_binding_and_limited_design_scope_are_enforced(self):
        plan = self.preview()
        admin2 = get_user_model().objects.create_superuser('excel_admin2', '', 'Test-password-383749')
        self.client.force_login(admin2)
        self.assertEqual(self.confirm(plan).status_code, 403)
        from platform_core.role_access import save_scopes
        member = get_user_model().objects.create_user('limited_designer')
        table = BusinessTable.objects.create(project=self.app, name='Allowed', fields=[])
        role = AccessRole.objects.create(name='Limited designer', permissions=['project.view', 'project.edit', 'form.view', 'form.design', 'form.record.create'])
        save_scopes(role, [{'projectId': self.app.pk, 'allForms': False, 'groups': [], 'tables': [table.pk]}])
        UserProjectRole.objects.create(user=member, project=self.app, role=role)
        self.client.force_login(member)
        self.assertEqual(self.client.post(self.url(), {'file': self.book()}).status_code, 403)

    def test_creation_checkpoint_is_saved_before_physical_schema_creation(self):
        from .models import ExcelFormPlan
        plan = self.preview(); self.assertEqual(self.confirm(plan).status_code, 200)
        def fail(table, *args):
            self.assertEqual(ExcelFormPlan.objects.get(pk=plan['id']).table_id, table.pk)
            raise RuntimeError('DDL unavailable')
        with patch('pipecloud.services.business_table_storage.sync_structure', side_effect=fail): job = self.execute()
        self.assertEqual(job.status, 'failed')
        self.assertIsNone(ExcelFormPlan.objects.get(pk=plan['id']).table_id)
        self.assertFalse(BusinessTable.objects.filter(project=self.app).exists())
        self.assertEqual(self.confirm(plan).status_code, 200)
        self.assertEqual(self.execute().status, 'succeeded')

    def test_worksheet_and_header_row_selection_and_padded_codes(self):
        book = Workbook(); book.active.title = 'Intro'; sheet = book.create_sheet('Business')
        sheet.append(['说明']); sheet.append(['代号', '数量']); sheet.append([7, 4]); sheet['A3'].number_format = '00000'
        content = BytesIO(); book.save(content)
        response = self.client.post(self.url(), {'file': SimpleUploadedFile('sheet.xlsx', content.getvalue()), 'sheet': 'Business', 'header_row': 2})
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual(data['sample'], [['00007', 4]])
        self.assertEqual(data['fields'][1]['type'], 'text')

    def test_retry_does_not_replace_records_added_to_the_created_form(self):
        plan = self.preview(); self.confirm(plan)
        with patch('platform_core.data.write', side_effect=ValueError('failed')): self.execute()
        table = BusinessTable.objects.get(project=self.app)
        from platform_core.data import DataContext, write
        write(DataContext(self.admin, self.app), table.pk, {'schemaRevision': 1, 'values': {'record_code': 'MANUAL', 'column_1': 'keep'}})
        self.assertEqual(self.confirm(plan).status_code, 200)
        job = self.execute()
        self.assertEqual(job.status, 'failed')
        self.assertEqual(table.rows.count(), 1)
        self.assertEqual(table.rows.get().values['column_1'], 'keep')

    def test_task_center_retry_blocks_option_changes_and_is_reused(self):
        from platform_core.context import Context
        plan = self.preview(); self.confirm(plan)
        with patch('pipecloud.services.business_table_storage.sync_structure', side_effect=RuntimeError('unavailable')):
            failed = self.execute()
        retry = jobs.retry(Context(self.admin, self.app), failed.pk)
        self.assertEqual(self.confirm(plan, name='Changed during retry').status_code, 400)
        response = self.confirm(plan)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['job']['id'], retry.pk)
        self.assertEqual(self.execute().status, 'succeeded')

    def test_inaccurate_workbook_dimensions_do_not_silently_drop_columns(self):
        from zipfile import ZipFile
        content = self.book().read(); source = BytesIO(content); output = BytesIO()
        import re
        with ZipFile(source) as original, ZipFile(output, 'w') as changed:
            for item in original.infolist():
                value = original.read(item.filename)
                if item.filename == 'xl/worksheets/sheet1.xml':
                    value = re.sub(rb'<dimension ref="[^"]+"', b'<dimension ref="A1:A1"', value)
                changed.writestr(item, value)
        response = self.client.post(self.url(), {'file': SimpleUploadedFile('dimension.xlsx', output.getvalue())})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()['headers']), 4)
        self.assertEqual(len(response.json()['sample'][0]), 4)

    def test_malformed_sheet_xml_is_rejected_as_an_invalid_upload(self):
        from zipfile import ZipFile
        source = BytesIO(self.book().read()); output = BytesIO()
        with ZipFile(source) as original, ZipFile(output, 'w') as changed:
            for item in original.infolist():
                value = b'<worksheet>' if item.filename == 'xl/worksheets/sheet1.xml' else original.read(item.filename)
                changed.writestr(item, value)
        self.client.raise_request_exception = False
        response = self.client.post(self.url(), {'file': SimpleUploadedFile('broken.xlsx', output.getvalue())})
        self.assertEqual(response.status_code, 400, response.content)
