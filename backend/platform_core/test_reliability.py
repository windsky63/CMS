import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, ImproperlyConfigured
from django.db import transaction, close_old_connections
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from .events import subscribe, publish, process
from .models import Event, Delivery, PluginPlan
from .registry import Plugin, validate, discover, configured_ids, installed, satisfies
from .lifecycle import preflight, propose, apply


class ReliableEventTests(TestCase):
    def test_event_retention_preserves_unfinished_deliveries(self):
        from datetime import timedelta
        from django.core.management import call_command
        from io import StringIO
        old=timezone.now()-timedelta(days=100)
        done=Event.objects.create(name='retention.done');pending=Event.objects.create(name='retention.pending')
        Event.objects.filter(pk__in=[done.pk,pending.pk]).update(created_at=old)
        Delivery.objects.create(event=done,subscriber='retention.test',status='done')
        Delivery.objects.create(event=pending,subscriber='retention.test',status='pending')
        call_command('prune_events',days=90,stdout=StringIO())
        self.assertTrue(Event.objects.filter(pk=done.pk).exists())
        call_command('prune_events',days=90,apply=True,stdout=StringIO())
        self.assertFalse(Event.objects.filter(pk=done.pk).exists());self.assertTrue(Event.objects.filter(pk=pending.pk).exists())

    def test_worker_reports_heartbeat(self):
        from .models import WorkerHeartbeat
        from django.core.management import call_command
        from io import StringIO
        with patch('platform_core.management.commands.process_events.time.sleep',side_effect=KeyboardInterrupt):
            call_command('process_events',watch=True,interval=1,stdout=StringIO())
        self.assertEqual(WorkerHeartbeat.objects.count(),1)
    def test_rollback_removes_outbox(self):
        with self.assertRaises(ValueError), transaction.atomic():
            publish('rollback.persisted', value=1)
            raise ValueError()
        self.assertFalse(Event.objects.filter(name='rollback.persisted').exists())

    def test_failure_backoff_replay_and_dead_letter(self):
        def fail(**payload): raise ValueError('delivery failed')
        subscribe('test.retry', 'retry.receiver', fail)
        event_id = publish('test.retry', value=1)
        with self.assertLogs('platform_core.events', level='ERROR'):
            for _ in range(8):
                Delivery.objects.filter(event_id=event_id).update(next_attempt_at=None)
                process(event_id)
        delivery = Delivery.objects.get(event_id=event_id)
        self.assertEqual((delivery.status, delivery.attempts), ('dead', 8))
        self.assertIn('ValueError', delivery.last_error)
        calls=[]
        subscribe('test.retry', 'retry.receiver', lambda **payload:calls.append(payload))
        delivery.status='pending';delivery.attempts=0;delivery.next_attempt_at=None;delivery.save()
        self.assertEqual(process(event_id),1)
        self.assertEqual(process(event_id),0)
        self.assertEqual(calls,[{'value':1}])

    def test_worker_recovers_missing_fast_callback(self):
        calls=[];subscribe('test.recovery','recovery.receiver',lambda **p:calls.append(p))
        event_id=publish('test.recovery',revision=3)
        self.assertEqual(calls,[])
        self.assertEqual(process(event_id),1)
        self.assertEqual(calls,[{'revision':3}])


class LifecycleTests(TestCase):
    def test_required_field_control_prevents_disabling(self):
        from pipecloud.models import BusinessTable, Project
        project=Project.objects.create(project_name='控件使用应用')
        BusinessTable.objects.create(project=project,name='控件表单',fields=[{'key':'code','control':'notifications.note'}])
        with self.assertRaises(ValidationError):preflight([key for key in discover() if key!='notifications'])

    def test_superseded_plan_rejected(self):
        first=propose(list(discover()),self.admin)
        second=propose(['listing','dashboard','assistant'],self.admin)
        apply(first.pk)
        apply(second.pk)
        with self.assertRaises(ValidationError):apply(first.pk)

    def setUp(self):
        initializer=patch('plugins.pipecloud.bootstrap.initialize')
        initializer.start();self.addCleanup(initializer.stop)
        self.folder=TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.artifact=Path(self.folder.name)/'plugins.json'
        self.state=Path(self.folder.name)/'state.json'
        self.entries=[{'id':p.id,'version':p.version,'apiVersion':p.api_version,'requires':p.requires,'fieldControls':[{'id':key,'baseType':value['base_type']} for key,value in p.field_controls.items()]} for p in discover().values()]
        self.artifact.write_text(json.dumps({'apiVersion':1,'plugins':self.entries}),encoding='utf-8')
        self.override=override_settings(ERP_FRONTEND_PLUGIN_ARTIFACT=self.artifact,ERP_PLUGIN_STATE_FILE=self.state,ERP_ENABLED_PLUGINS=None)
        self.override.enable();self.addCleanup(self.override.disable);self.addCleanup(installed.cache_clear)
        self.admin=get_user_model().objects.create_superuser('plugin_admin','','safe-test-password')

    def test_preflight_and_frontend_version_rejection(self):
        enabled=list(discover())
        self.assertTrue(preflight(enabled)['restart_required'])
        self.entries[0]['version']='9.9.9'
        self.artifact.write_text(json.dumps({'apiVersion':1,'plugins':self.entries}),encoding='utf-8')
        with self.assertRaises(ValidationError):preflight(enabled)

    def test_pending_event_prevents_disabling_subscriber(self):
        e=Event.objects.create(name='approval.changed')
        Delivery.objects.create(event=e,subscriber='notifications.approval')
        with self.assertRaises(ValidationError):preflight([key for key in discover() if key!='notifications'])

    def test_running_approval_prevents_disabling(self):
        with patch('pipecloud.models.WorkflowInstance.objects.filter') as query:
            query.return_value.exists.return_value=True
            with self.assertRaises(ValidationError):preflight(['listing','dashboard','assistant'])

    def test_plan_audit_apply_and_recovery(self):
        plan=propose(list(discover()),self.admin)
        result=apply(plan.pk)
        self.assertEqual(result['plan_id'],plan.pk)
        self.assertEqual(set(configured_ids()),set(discover()))
        plan.refresh_from_db();self.assertEqual(plan.status,'applied')
        self.assertEqual(apply(plan.pk)['plan_id'],plan.pk)
        self.assertEqual(PluginPlan.objects.get(pk=plan.pk).actor,self.admin)

    def test_admin_only_management(self):
        url='/api/pipecloud/platform/plugins/manage/'
        self.assertEqual(self.client.get(url).status_code,401)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code,200)
        response=self.client.post(url,{'enabled':list(discover())},content_type='application/json')
        self.assertEqual(response.status_code,201)
        self.assertFalse(self.state.exists())

    def test_dependency_versions(self):
        self.assertTrue(satisfies('1.4.0','>=1.0.0,<2.0.0'))
        self.assertFalse(satisfies('2.0.0','>=1.0.0,<2.0.0'))
        with self.assertRaises(ImproperlyConfigured):validate([Plugin('a',requires=('b',),dependency_versions={'b':'>=2.0.0'}),Plugin('b')])

    def test_undeclared_cross_plugin_import_is_reported(self):
        from .boundaries import violations
        with TemporaryDirectory() as directory:
            folder=Path(directory)/'backend/plugins/listing';folder.mkdir(parents=True)
            (folder/'bad.py').write_text('from plugins.approval.services.workflows import start\n',encoding='utf-8')
            (Path(directory)/'frontend/src/plugins').mkdir(parents=True)
            self.assertTrue(any('undeclared dependency' in line for line in violations(Path(directory))))


def short_text(value):
    if len(value)>3: raise ValueError('Maximum three characters')
    return value


class FieldControlTests(TestCase):
    def test_backend_validator_and_disabled_control(self):
        from pipecloud.services.business_tables import normalize, TableError
        field={'key':'code','label':'编号','type':'text','required':True,'control':'example.note'}
        with patch('platform_core.registry.field_control',return_value={'base_type':'text','validator':'platform_core.test_reliability.short_text'}):
            self.assertEqual(normalize(field,'abc'),'abc')
            with self.assertRaises(TableError):normalize(field,'abcd')
        with patch('platform_core.registry.field_control',return_value=None):
            with self.assertRaises(TableError):normalize(field,'abc')

    def test_generated_model_plugin_is_complete(self):
        import importlib.util
        from django.conf import settings
        spec=importlib.util.spec_from_file_location('model_scaffold',settings.BASE_DIR.parent/'scripts/create_plugin.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with TemporaryDirectory() as directory:
            root=Path(directory);module.create(root,'example_model',True)
            base=root/'backend/plugins/example_model'
            for name in ('models.py','apps.py','api.py','views.py','services.py','validators.py','migrations/__init__.py'):
                self.assertTrue((base/name).exists())
            for path in base.rglob('*.py'):compile(path.read_text(encoding='utf-8'),str(path),'exec')


def upgrade_configuration(values):
    values['new_option']=True
    return values


class ConfigurationTests(TestCase):
    def test_ai_tool_contract_available_for_authorized_designer(self):
        from plugins.assistant.services.assistant_tools import AssistantToolExecutor
        names={tool['function']['name'] for tool in AssistantToolExecutor(None,project=self.project,user=self.admin).definitions}
        self.assertTrue({'get_business_tables','design_business_table'}.issubset(names))
    def setUp(self):
        from pipecloud.models import Project
        self.project=Project.objects.create(project_name='插件配置测试')
        self.admin=get_user_model().objects.create_superuser('configuration_admin','','test-password-7843')

    def test_config_revision_and_audit(self):
        from .configuration import save, read
        from .models import ConfigurationAudit
        result=save(self.project,self.admin,'listing',{'values':{'label':'test'},'revision':0,'version':1})
        self.assertEqual(read(self.project,self.admin,'listing')['revision'],1)
        with self.assertRaises(ValidationError):save(self.project,self.admin,'listing',{'values':{},'revision':0,'version':1})
        self.assertEqual(ConfigurationAudit.objects.filter(configuration=result).count(),1)

    def test_preview_upgrade_apply_and_repeat(self):
        from .configuration import upgrade
        from .models import PluginConfiguration, ConfigurationAudit
        record=PluginConfiguration.objects.create(project=self.project,plugin_id='listing',version=1,values={'label':'test'})
        plugin=Plugin('listing',config_version=2,config_upgrades={'1':'platform_core.test_reliability.upgrade_configuration'})
        with patch('platform_core.configuration.plugin_for',return_value=plugin):
            result=upgrade(self.project,self.admin,'listing')
            self.assertFalse(result['written']);record.refresh_from_db();self.assertEqual(record.version,1)
            self.assertTrue(upgrade(self.project,self.admin,'listing',True)['written'])
            self.assertFalse(upgrade(self.project,self.admin,'listing',True)['written'])
        record.refresh_from_db();self.assertEqual(record.version,2);self.assertTrue(record.values['new_option'])
        self.assertEqual(ConfigurationAudit.objects.filter(configuration=record).count(),1)

    def test_cross_project_configuration_denied(self):
        user=get_user_model().objects.create_user('unauthorized_config')
        self.client.force_login(user)
        response=self.client.get(f'/api/pipecloud/platform/plugins/listing/configuration/?project_id={self.project.pk}')
        self.assertEqual(response.status_code,403)


class ConcurrentDeliveryTests(TransactionTestCase):
    def test_two_workers_deliver_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        calls=[];subscribe('test.concurrent','concurrent.receiver',lambda **payload:calls.append(payload))
        with patch('platform_core.events.process',return_value=0):event_id=publish('test.concurrent',value=1)
        barrier=Barrier(2)
        def worker():
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                return process(event_id)
            finally:close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:worker(),range(2)))
        self.assertEqual(sum(results),1)
        self.assertEqual(calls,[{'value':1}])
