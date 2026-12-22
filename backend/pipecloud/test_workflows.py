from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, Client
from pipecloud.models import Project, BusinessTable, BusinessTableRow, WorkflowDefinition, WorkflowInstance, AccessRole, UserProjectRole
from plugins.approval.services import workflows as service


class WorkflowTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('workflow_admin', '', 'test-pass-63825')
        self.a = User.objects.create_user('approver_a')
        self.b = User.objects.create_user('approver_b')
        self.outsider = User.objects.create_user('outsider')
        self.project = Project.objects.create(project_name='审批测试')
        self.other = Project.objects.create(project_name='其他应用')
        role = AccessRole.objects.create(name='审批成员', permissions=['form.view', 'workflow.start'])
        for u in (self.a, self.b): UserProjectRole.objects.create(user=u, project=self.project, role=role)
        self.table = BusinessTable.objects.create(project=self.project, name='申请单', fields=[])
        self.row = BusinessTableRow.objects.create(table=self.table, values={'amount': 100})

    def publish(self, mode='all', cc=True):
        nodes = [{'name':'部门审批','kind':'approval','mode':mode,'users':[self.a.pk,self.b.pk]}]
        if cc: nodes.append({'name':'知会','kind':'cc','mode':'all','users':[self.b.pk]})
        return service.publish(self.project,self.admin,{'table_id':self.table.pk,'name':'申请审批','nodes':nodes})

    def start(self):
        return service.start(self.project,self.a,{'row_id':self.row.pk,'row_revision':1})

    def act(self, instance, user, action, **extra):
        instance.refresh_from_db()
        return service.act(self.project,user,instance.pk,{'revision':instance.revision,'action':action,**extra})

    def test_all_approval_and_cc(self):
        self.publish(); i=self.start()
        self.act(i,self.a,'approve'); i.refresh_from_db();self.assertEqual(i.status,'running')
        self.act(i,self.b,'approve');i.refresh_from_db();self.assertEqual(i.status,'approved')
        self.assertTrue(service.payload(i,self.b)['canRead'])
        self.act(i,self.b,'read');self.assertFalse(service.payload(i,self.b)['canRead'])
        self.assertEqual(i.events.count(),4)

    def test_any_cancels_other_tasks(self):
        self.publish('any',False);i=self.start();self.act(i,self.a,'approve')
        i.refresh_from_db();self.assertEqual(i.status,'approved')
        self.assertEqual(i.tasks.get(user=self.b).status,'cancelled')
        with self.assertRaises(ValidationError):self.act(i,self.b,'approve')

    def test_reject_requires_comment_and_allows_restart(self):
        self.publish();i=self.start()
        with self.assertRaises(ValidationError):self.act(i,self.a,'reject')
        self.act(i,self.a,'reject',comment='补充附件')
        self.assertNotEqual(self.start().pk,i.pk)

    def test_withdraw_permissions_duplicate_and_stale(self):
        self.publish();i=self.start()
        with self.assertRaises(ValidationError):self.start()
        with self.assertRaises(PermissionDenied):self.act(i,self.b,'withdraw')
        with self.assertRaises(WorkflowInstance.DoesNotExist):self.act(i,self.outsider,'approve')
        self.act(i,self.a,'approve')
        with self.assertRaises(ValidationError):service.act(self.project,self.b,i.pk,{'revision':1,'action':'approve'})
        self.act(i,self.a,'withdraw');self.start()

    def test_version_and_data_snapshot(self):
        d=self.publish();i=self.start()
        service.publish(self.project,self.admin,{'table_id':self.table.pk,'name':'新版','nodes':[{'name':'新审批','kind':'approval','mode':'any','users':[self.b.pk]}],'version':d.version})
        self.row.values={'amount':200};self.row.save()
        i.refresh_from_db();self.assertEqual(i.snapshot['values']['amount'],100)
        self.assertEqual(i.nodes[0]['mode'],'all');self.assertEqual(i.definition_version,1)
        with self.assertRaises(ValidationError):service.publish(self.project,self.admin,{'table_id':self.table.pk,'name':'旧版本','nodes':d.nodes,'version':1})

    def test_cross_project_and_api_access(self):
        self.publish();i=self.start()
        with self.assertRaises(WorkflowInstance.DoesNotExist):service.visible(self.other,self.admin).get(pk=i.pk)
        c=Client();c.force_login(self.outsider)
        self.assertEqual(c.get(f'/api/pipecloud/workflows/instances/?project_id={self.project.pk}').status_code,403)
        c.force_login(self.b)
        self.assertEqual(c.get(f'/api/pipecloud/workflows/instances/{i.pk}/?project_id={self.other.pk}').status_code,403)
        self.assertEqual(c.get(f'/api/pipecloud/workflows/instances/{i.pk}/?project_id={self.project.pk}').status_code,200)
        self.assertEqual(c.post(f'/api/pipecloud/workflows/definitions/?project_id={self.project.pk}',data={'table_id':self.table.pk},content_type='application/json').status_code,403)

    def test_invalid_participant_and_multi_stage(self):
        with self.assertRaises(ValidationError):service.validate_nodes(self.project,[{'name':'无权人员','kind':'approval','mode':'all','users':[self.outsider.pk]}])
        d=self.publish('any',False)
        d.nodes.append({'name':'复核','kind':'approval','mode':'all','users':[self.b.pk]});d.save()
        i=self.start();self.act(i,self.a,'approve');i.refresh_from_db()
        self.assertEqual(i.position,1);self.assertEqual(i.status,'running')
        self.act(i,self.b,'approve');i.refresh_from_db();self.assertEqual(i.status,'approved')
