from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied,ValidationError
from django.test import TransactionTestCase
from django.utils import timezone
from pipecloud.models import Project,BusinessTable,AccessRole,UserProjectRole,WorkflowTask
from pipecloud.services import business_tables as forms,business_table_storage as storage
from platform_core.models import Event
from .services import workflows
from .services.timeouts import process


class AdvancedApprovalTests(TransactionTestCase):
    def setUp(self):
        users=get_user_model();self.admin=users.objects.create_superuser('flow_rules_admin','','Test-password-849372');self.user=users.objects.create_user('flow_rules_user')
        self.project=Project.objects.create(project_name='审批增强')
        self.role=AccessRole.objects.create(name='审批发布者',permissions=['form.view','form.record.edit','workflow.design','workflow.start','project.view'])
        UserProjectRole.objects.create(user=self.user,project=self.project,role=self.role)
        self.table=forms.save_definition(self.project,{'name':'单据','fields':[{'key':'code','label':'编号','type':'text','unique':True,'required':True},{'key':'amount','label':'金额','type':'money'},{'key':'status','label':'状态','type':'text'}]})
        self.row=forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'values':{'code':'A','amount':'20.00','status':'draft'}})

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def node(self,**values):return {'name':'审核','users':[self.user.pk],'kind':'approval','mode':'all',**values}
    def publish(self,nodes):return workflows.publish(self.project,self.user,{'table_id':self.table.pk,'name':'审批','nodes':nodes})
    def start(self):return workflows.start(self.project,self.user,{'row_id':self.row.pk,'row_revision':self.row.revision})

    def test_transfer_and_supplement(self):
        self.publish([self.node(substitutes=[self.admin.pk],supplement='status')])
        instance=self.start()
        task=instance.tasks.get()
        command=dict(action='transfer',revision=instance.revision,task_id=task.pk,comment='交接')
        with self.assertRaises(PermissionDenied):
            workflows.act(self.project,self.user,instance.pk,dict(command,target=self.user.pk))
        instance=workflows.act(self.project,self.user,instance.pk,dict(command,target=self.admin.pk))
        approve=dict(action='approve',revision=instance.revision,row_revision=0,schema_revision=1,supplement='核验通过')
        with self.assertRaises(forms.TableError):
            workflows.act(self.project,self.admin,instance.pk,approve)
        instance=workflows.act(self.project,self.admin,instance.pk,dict(approve,row_revision=self.row.revision))
        self.row.refresh_from_db()
        self.assertEqual(self.row.values['status'],'核验通过')
        self.assertEqual(instance.status,'approved')
        self.assertEqual(instance.snapshot['values']['status'],'draft')

    def test_canvas_layout_roundtrip_and_instance_snapshot(self):
        layout={'start':{'x':24,'y':32},'end':{'x':600,'y':720}}
        node=self.node(diagram={'x':240,'y':160},canvas=layout)
        definition=self.publish([node])
        definition.refresh_from_db()
        self.assertEqual(definition.nodes[0]['canvas'],layout)
        self.assertEqual(definition.nodes[0]['diagram'],node['diagram'])
        instance=self.start()
        self.assertEqual(instance.nodes[0]['canvas'],layout)
        for point in ({'x':float('inf'),'y':1},{'x':True,'y':1},{'x':10001,'y':0}, {'x':0}):
            with self.subTest(point=point),self.assertRaises(ValidationError):
                workflows.validate_nodes(self.project,[self.node(diagram=point)],table=self.table,publisher=self.user)

    def test_parallel_join_waits_for_every_branch_then_enters_next_node(self):
        self.publish([{'name':'汇合','kind':'join','children':[self.node(name='财务'),self.node(name='采购')]},self.node(name='终审')])
        instance=self.start()
        tasks=list(instance.tasks.order_by('position'))
        self.assertEqual([task.position for task in tasks],[0,1])
        self.assertTrue(workflows.payload(instance,self.user)['canApprove'])
        self.assertNotIn(2,list(instance.tasks.values_list('position',flat=True)))
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve','task_id':tasks[0].pk})
        instance.refresh_from_db()
        self.assertEqual(instance.position,0)
        self.assertEqual(instance.status,'running')
        self.assertEqual(instance.tasks.filter(status='pending').count(),1)
        with self.assertRaises(ValidationError):
            workflows.act(self.project,self.user,instance.pk,{'revision':1,'action':'approve'})
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve','task_id':tasks[1].pk})
        instance.refresh_from_db()
        self.assertEqual(instance.position,2)
        self.assertTrue(instance.tasks.filter(position=2,status='pending').exists())
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
        instance.refresh_from_db()
        self.assertEqual(instance.status,'approved')

    def test_parallel_branch_permissions_and_or_signing_are_independent(self):
        other=get_user_model().objects.create_user('parallel_other')
        UserProjectRole.objects.create(user=other,project=self.project,role=self.role)
        self.publish([{'name':'双部门汇合','kind':'join','children':[
            self.node(name='任一签',users=[self.user.pk,other.pk],mode='any'),
            self.node(name='另一部门',users=[other.pk]),
        ]}])
        instance=self.start()
        foreign=instance.tasks.get(position=1,user=other)
        with self.assertRaises(PermissionDenied):
            workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve','task_id':foreign.pk})
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
        instance.refresh_from_db()
        self.assertEqual(instance.status,'running')
        self.assertEqual(instance.tasks.filter(position=0,status='cancelled').count(),1)
        self.assertTrue(workflows.payload(instance,other)['canApprove'])
        workflows.act(self.project,other,instance.pk,{'revision':instance.revision,'action':'approve','task_id':foreign.pk})
        instance.refresh_from_db()
        self.assertEqual(instance.status,'approved')

    def test_parallel_rejection_cancels_other_branch(self):
        self.publish([{'name':'汇合','kind':'join','children':[self.node(name='A'),self.node(name='B')]}])
        instance=self.start()
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'reject','comment':'退回'})
        instance.refresh_from_db()
        self.assertEqual(instance.status,'rejected')
        self.assertEqual(instance.tasks.filter(status='cancelled').count(),1)
        self.assertFalse(instance.tasks.filter(status='pending').exists())

    def test_nested_subprocess_returns_to_parent_and_preserves_snapshot(self):
        definition=self.publish([{'name':'采购子流程','kind':'subprocess','children':[
            self.node(name='子流程审批'),
            {'name':'内部会审','kind':'join','children':[self.node(name='财务'),self.node(name='仓库')]},
        ]},self.node(name='父流程终审')])
        instance=self.start()
        self.assertEqual(len(instance.nodes),4)
        self.assertEqual(instance.position,0)
        definition.nodes=[self.node(name='新版本')]
        definition.save()
        for count in range(4):
            workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
            instance.refresh_from_db()
        self.assertEqual(instance.status,'approved')
        self.assertIn('采购子流程',instance.nodes[0]['name'])
        self.assertEqual(instance.tasks.count(),4)

    def test_parallel_condition_skip_does_not_block_join(self):
        self.publish([{'name':'条件汇合','kind':'join','children':[
            self.node(name='跳过',when={'field':'amount','op':'gt','value':'100'}),
            self.node(name='执行'),
        ]}])
        instance=self.start()
        self.assertEqual(instance.tasks.count(),1)
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
        instance.refresh_from_db()
        self.assertEqual(instance.status,'approved')

    def test_composite_node_validation(self):
        for node in (
            {'name':'空子流程','kind':'subprocess','children':[]},
            {'name':'错误汇合','kind':'join','children':[self.node()]},
            {'name':'抄送汇合','kind':'join','children':[self.node(),self.node(kind='cc')]},
        ):
            with self.subTest(node=node),self.assertRaises(ValidationError):
                self.publish([node])
        node=self.node()
        for _ in range(5): node={'name':'嵌套','kind':'subprocess','children':[node]}
        with self.assertRaises(ValidationError): self.publish([node])

    def test_condition_skip_and_writeback_are_transactional(self):
        self.publish([self.node(when={'field':'amount','op':'gt','value':'100'}),self.node(writeback={'status':'approved'},timeout_hours=1)])
        instance=self.start();self.assertEqual(instance.position,1);self.assertEqual(instance.tasks.count(),1)
        self.assertIsNotNone(instance.tasks.get().due_at)
        workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
        self.row.refresh_from_db();self.assertEqual(self.row.values['status'],'approved')
        instance.refresh_from_db();self.assertEqual(instance.status,'approved')

    def test_no_matching_node_never_auto_approves(self):
        self.publish([self.node(when={'field':'amount','op':'gt','value':'100'})])
        with self.assertRaises(ValidationError):self.start()
        self.assertFalse(self.row.workflows.exists())

    def test_revoked_writeback_authority_rolls_back_approval(self):
        self.publish([self.node(writeback={'status':'approved'})]);instance=self.start()
        self.role.permissions=['form.view','workflow.start','project.view'];self.role.save()
        with self.assertRaises(PermissionDenied):workflows.act(self.project,self.user,instance.pk,{'revision':instance.revision,'action':'approve'})
        instance.refresh_from_db();self.row.refresh_from_db()
        self.assertEqual(instance.status,'running');self.assertEqual(instance.tasks.get().status,'pending');self.assertEqual(self.row.values['status'],'draft')

    def test_timeout_reminds_once_and_keeps_record_locked(self):
        self.publish([self.node(timeout_hours=1)]);instance=self.start()
        WorkflowTask.objects.filter(instance=instance).update(due_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(process(),1);self.assertEqual(process(),0)
        instance.refresh_from_db();self.assertEqual(instance.status,'running')
        self.assertTrue(Event.objects.filter(name='notification.requested',payload__key=f'approval.overdue.{instance.tasks.get().pk}').exists())
        with self.assertRaises(ValidationError):forms.save_row(self.project,self.table.pk,{'schemaRevision':1,'revision':self.row.revision,'values':self.row.values},self.row.pk)
