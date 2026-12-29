import json
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase, TestCase, Client
from django.contrib.auth import get_user_model
from pipecloud.models import Project, AccessRole, UserProjectRole, BusinessTable
from plugins.assistant.services.assistant import KNOWLEDGE


class AdminInitializationTests(TestCase):
    def setUp(self):
        self.environment = patch.dict('os.environ', {
            'ERP_ADMIN_USERNAME': 'testadmin',
            'ERP_ADMIN_PASSWORD': 'Test-password-with-entropy-5830',
            'ERP_ADMIN_EMAIL': '',
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_create_repeat_and_sync_password(self):
        call_command('init_admin', stdout=StringIO())
        user = get_user_model().objects.get(username='testadmin')
        self.assertTrue(user.is_superuser and user.is_staff and user.is_active)
        self.assertTrue(user.check_password('Test-password-with-entropy-5830'))
        original_hash = user.password
        call_command('init_admin', stdout=StringIO())
        user.refresh_from_db()
        self.assertEqual(user.password, original_hash)
        with patch.dict('os.environ', {'ERP_ADMIN_PASSWORD': 'Changed-password-63825'}):
            call_command('init_admin', check=True, stdout=StringIO())
            user.refresh_from_db()
            self.assertEqual(user.password, original_hash)
            call_command('init_admin', stdout=StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password('Changed-password-63825'))

    def test_check_does_not_create(self):
        call_command('init_admin', check=True, stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())

    def test_existing_regular_user_not_promoted(self):
        user = get_user_model().objects.create_user('testadmin')
        with self.assertRaises(CommandError):
            call_command('init_admin', stdout=StringIO())
        user.refresh_from_db()
        self.assertFalse(user.is_superuser)

    def test_invalid_or_missing_password_does_not_create(self):
        for password in ('', '123'):
            with patch.dict('os.environ', {'ERP_ADMIN_PASSWORD': password}):
                with self.assertRaises(CommandError):
                    call_command('init_admin', stdout=StringIO())
        self.assertFalse(get_user_model().objects.exists())


class InitializationTests(TransactionTestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.config = json.loads((settings.BASE_DIR / 'initial_data/example.json').read_text(encoding='utf-8'))
        self.path = Path(self.directory.name) / 'init.json'

    def run_init(self, check=False):
        self.path.write_text(json.dumps(self.config), encoding='utf-8')
        call_command('init_erp', config=self.path, check=check, stdout=StringIO())

    def tearDown(self):
        # Dynamic physical tables are outside Django's migration-managed flush.
        from pipecloud.services.business_table_storage import drop_table
        for table in BusinessTable.objects.all():
            drop_table(table)

    def test_dependency_order_and_repeat_preserve_ids_and_revisions(self):
        from pipecloud.models import BusinessTableRow, BusinessTableLink
        from pipecloud.services.business_table_storage import table_model
        self.run_init()
        before = list(BusinessTableRow.objects.values_list('pk', 'revision', 'values'))
        definitions = list(BusinessTable.objects.values_list('pk', 'revision', 'fields'))
        self.run_init()
        self.assertEqual(before, list(BusinessTableRow.objects.values_list('pk', 'revision', 'values')))
        self.assertEqual(definitions, list(BusinessTable.objects.values_list('pk', 'revision', 'fields')))
        self.assertEqual(BusinessTableLink.objects.count(), 1)
        for table in BusinessTable.objects.all():
            self.assertEqual(table_model(table).objects.count(), 1)

    def test_check_does_not_write(self):
        self.run_init(check=True)
        self.assertFalse(Project.objects.exists())
        self.assertFalse(BusinessTable.objects.exists())

    def test_existing_data_conflict_does_not_overwrite(self):
        self.run_init()
        self.config['tables'][1]['rows'][0]['name'] = 'Changed'
        with self.assertRaises(CommandError):
            self.run_init()
        self.assertEqual(BusinessTable.objects.get(name='供应商').rows.get().values['name'], '示例供应商')

    def test_schema_conflict_before_creating_new_tables(self):
        self.run_init()
        added = deepcopy(self.config['tables'][1])
        added['name'] = '新表'
        self.config['tables'].insert(0, added)
        self.config['tables'][2]['fields'][1]['label'] = '新名称'
        with self.assertRaises(CommandError):
            self.run_init()
        self.assertFalse(BusinessTable.objects.filter(name='新表').exists())

    def test_invalid_reference_rejected_without_writes(self):
        self.config['tables'][0]['fields'][1]['reference']['table'] = 'Missing'
        with self.assertRaises(CommandError):
            self.run_init()
        self.assertFalse(Project.objects.exists())

    def test_duplicate_project_rejected(self):
        for _ in range(2):
            Project.objects.create(project_name=self.config['project'])
        with self.assertRaises(CommandError):
            self.run_init()

    def test_missing_reference_value_rejected_without_writes(self):
        self.config['tables'][0]['rows'][0]['supplier'] = 'Missing'
        with self.assertRaises(CommandError):
            self.run_init(check=True)
        self.assertFalse(Project.objects.exists())

    def test_cycle_rejected_without_writes(self):
        self.config['tables'][1]['fields'][1]['reference'] = {'table': '采购单', 'field': 'code'}
        with self.assertRaises(CommandError):
            self.run_init()
        self.assertFalse(Project.objects.exists())

    def test_empty_config_and_override(self):
        self.path.write_text('{"format_version":1,"project":"Default","tables":[]}', encoding='utf-8')
        for _ in range(2):
            call_command('init_erp', config=self.path, project='Override', stdout=StringIO())
        self.assertEqual(Project.objects.filter(project_name='Override').count(), 1)
        from platform_core.registry import installed
        self.assertEqual(set(Project.objects.values_list('project_name', flat=True)),
                         {'Override', *(plugin.default_application['name'] for plugin in installed() if plugin.default_application)})

class FoundationTests(TransactionTestCase):
    def tearDown(self):
        from pipecloud.services.business_table_storage import drop_table
        for table in BusinessTable.objects.all(): drop_table(table)
        super().tearDown()

    def setUp(self):
        self.admin=get_user_model().objects.create_superuser('root','root@example.com','secure-password-123')
        self.user=get_user_model().objects.create_user('viewer',password='secure-password-123')
        self.a=Project.objects.create(project_name='A')
        self.b=Project.objects.create(project_name='B')
        role=AccessRole.objects.create(name='Reader',permissions=['project.view','form.view','dashboard.view'])
        UserProjectRole.objects.create(user=self.user,project=self.a,role=role)
        self.client.force_login(self.admin)
    def post(self,url,data):return self.client.post(url,json.dumps(data),content_type='application/json')
    def test_table_records_and_space_boundary(self):
        url=f'/api/pipecloud/business-tables/?project_id={self.a.pk}'
        response=self.post(url,{'name':'Customers','fields':[{'key':'name','label':'Name','type':'text','required':True,'unique':True}]})
        self.assertEqual(response.status_code,200,response.content)
        tid=response.json()['table']['id']
        records=f'/api/pipecloud/business-tables/{tid}/rows/?project_id={self.a.pk}'
        self.assertEqual(self.post(records,{'schemaRevision':1,'values':{'name':'Acme'}}).status_code,200)
        self.assertEqual(self.post(records,{'schemaRevision':1,'values':{'name':'Acme'}}).status_code,400)
        self.assertEqual(self.client.get(f'/api/pipecloud/business-tables/{tid}/?project_id={self.b.pk}').status_code,404)
        board=self.client.get(f'/api/pipecloud/projects/{self.a.pk}/data-dashboard/').json()
        self.assertEqual(board['tables'][0]['count'],1)
        row=self.client.get(records).json()['rows'][0]
        detail=f'/api/pipecloud/business-tables/{tid}/rows/{row["id"]}/?project_id={self.a.pk}'
        patch={'schemaRevision':1,'revision':row['revision'],'values':{'name':'Updated'}}
        changed=self.client.patch(detail,json.dumps(patch),content_type='application/json')
        self.assertEqual(changed.status_code,200,changed.content)
        self.assertEqual(self.client.patch(detail,json.dumps(patch),content_type='application/json').status_code,400)
        revision=changed.json()['row']['revision']
        self.assertEqual(self.client.delete(detail,json.dumps({'revision':revision,'schemaRevision':1}),content_type='application/json').status_code,200)
    def test_permissions_and_removed_routes(self):
        self.client.force_login(self.user)
        self.assertEqual(len(self.client.get('/api/pipecloud/projects/').json()['rows']),1)
        self.assertEqual(self.client.get(f'/api/pipecloud/projects/{self.b.pk}/data-dashboard/').status_code,403)
        self.assertEqual(self.post(f'/api/pipecloud/business-tables/?project_id={self.a.pk}',{}).status_code,403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/api/pipecloud/plans/welding/').status_code,404)
        self.assertTrue(KNOWLEDGE.status()['configured'])
        response=self.post('/api/pipecloud/assistant/chat/',{'messages':[{'role':'user','content':'通用CMS框架'}]})
        self.assertEqual(response.status_code,200)
        stream=b''.join(response.streaming_content).decode()
        self.assertIn('event: done',stream)
        self.assertNotIn('event: error',stream)
    def test_csrf_and_login(self):
        c=Client(enforce_csrf_checks=True)
        self.assertEqual(c.get('/api/pipecloud/projects/').status_code,401)
        c.force_login(self.admin)
        self.assertEqual(c.post('/api/pipecloud/projects/',json.dumps({'name':'test'}),content_type='application/json').status_code,403)
        token=c.get('/api/pipecloud/accounts/csrf/').json()['token']
        self.assertEqual(c.post('/api/pipecloud/projects/',json.dumps({'name':'test'}),content_type='application/json',HTTP_X_CSRFTOKEN=token).status_code,201)
