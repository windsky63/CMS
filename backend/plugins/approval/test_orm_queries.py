import json

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase, RequestFactory
from django.test.utils import CaptureQueriesContext

from pipecloud.models import (Project, BusinessTable, BusinessTableRow, AccessRole,
                             UserProjectRole, WorkflowDefinition, WorkflowInstance, WorkflowTask)
from .services import workflows
from .views.workflows import instances
from platform_core.models import Department, ApplicationPerson, RoleApplicationAccess, RoleScopePolicy


class ApprovalQueryTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user('approval_query_user')
        self.other = get_user_model().objects.create_user('approval_query_other')
        self.project = Project.objects.create(project_name='approval query boundary')
        role = AccessRole.objects.create(name='approval query role', permissions=['form.view', 'workflow.manage'])
        UserProjectRole.objects.create(user=self.user, project=self.project, role=role)
        self.table = BusinessTable.objects.create(project=self.project, name='query form')
        self.row = BusinessTableRow.objects.create(table=self.table)
        self.definition = WorkflowDefinition.objects.create(table=self.table, name='query approval')

    def node(self, **kwargs):
        return dict(name='review', kind='approval', mode='all', users=[self.user.pk], **kwargs)

    def instance(self, **kwargs):
        return WorkflowInstance.objects.create(definition=self.definition, row=self.row,
            starter=self.user, title='review', definition_version=1, nodes=[self.node()], **kwargs)

    def listing(self):
        request = RequestFactory().get('/', {'project_id':self.project.pk, 'box':'all'})
        request.user = self.user
        with CaptureQueriesContext(connection) as queries:
            response = instances(request)
        self.assertEqual(response.status_code, 200)
        return json.loads(response.content), len(queries)

    def test_list_queries_do_not_grow_with_instance_count(self):
        first = self.instance()
        WorkflowTask.objects.create(instance=first, user=self.user, position=0, kind='approval')
        one, small = self.listing()
        for _ in range(9):
            item = self.instance()
            WorkflowTask.objects.create(instance=item, user=self.user, position=0, kind='approval')
        many, large = self.listing()
        self.assertEqual(len(one['instances']), 1)
        self.assertEqual(len(many['instances']), 10)
        self.assertTrue(all(item['canApprove'] for item in many['instances']))
        print(f'approval list queries: 1={small}, 10={large}')
        self.assertLessEqual(large, small + 1)

    def test_visible_queries_do_not_grow_with_form_count(self):
        with CaptureQueriesContext(connection) as queries:
            list(workflows.visible(self.project, self.user))
        small = len(queries)
        BusinessTable.objects.bulk_create([BusinessTable(project=self.project, name=f'form {i}') for i in range(9)])
        with CaptureQueriesContext(connection) as queries:
            list(workflows.visible(self.project, self.user))
        print(f'approval visible queries: 1={small}, 10={len(queries)}')
        self.assertLessEqual(len(queries), small + 1)

    def test_recursive_validation_reads_members_once(self):
        with CaptureQueriesContext(connection) as queries:
            workflows.validate_nodes(self.project, [self.node()])
        small = len(queries)
        nested = [{'name':'sub', 'kind':'subprocess', 'children':[self.node()]} for _ in range(10)]
        with CaptureQueriesContext(connection) as queries:
            result = workflows.validate_nodes(self.project, nested)
        self.assertEqual(len(result), 10)
        print(f'approval validation queries: 1={small}, nested10={len(queries)}')
        self.assertLessEqual(len(queries), small)

    def test_parallel_advance_inserts_tasks_in_one_batch(self):
        item = self.instance()
        item.nodes = [self.node(parallel_group='same') for _ in range(10)]
        with CaptureQueriesContext(connection) as queries:
            workflows.advance(item)
        inserts = [query for query in queries if query['sql'].startswith('INSERT')]
        self.assertEqual(item.tasks.count(), 10)
        self.assertEqual(item.status, 'running')
        print(f'approval parallel task inserts: {len(inserts)}')
        self.assertEqual(len(inserts), 1)

    def test_department_resolution_queries_do_not_grow_with_nodes(self):
        Department.objects.create(code='query-department',name='query department',manager=self.user)
        node=self.node(assignee={'type':'department_manager','department_code':'query-department'})
        with CaptureQueriesContext(connection) as queries:
            workflows.validate_nodes(self.project,[node])
        small=len(queries)
        with CaptureQueriesContext(connection) as queries:
            result=workflows.validate_nodes(self.project,[node for _ in range(10)])
        self.assertTrue(all(item['users']==[self.user.pk] for item in result))
        print(f'approval department queries: 1={small}, 10={len(queries)}')
        self.assertLessEqual(len(queries),small)

    def test_starter_department_is_resolved_once(self):
        department=Department.objects.create(code='starter-department',name='starter department',manager=self.user)
        ApplicationPerson.objects.create(user=self.user,department=department)
        node=self.node(assignee={'type':'starter_manager'})
        with CaptureQueriesContext(connection) as queries:
            workflows.validate_nodes(self.project,[node],starter=self.user)
        small=len(queries)
        with CaptureQueriesContext(connection) as queries:
            result=workflows.validate_nodes(self.project,[node for _ in range(10)],starter=self.user)
        self.assertTrue(all(item['users']==[self.user.pk] for item in result))
        print(f'approval starter queries: 1={small}, 10={len(queries)}')
        self.assertLessEqual(len(queries),small)

    def test_visible_scope_and_revocation_are_checked_on_each_call(self):
        item=self.instance()
        item.starter=self.other
        item.save(update_fields=['starter'])
        role=UserProjectRole.objects.get(user=self.user,project=self.project).role
        RoleScopePolicy.objects.create(role=role)
        scope=RoleApplicationAccess.objects.create(role=role,project=self.project,all_forms=False,tables=[self.table.pk])
        self.assertEqual(list(workflows.visible(self.project,self.user).values_list('pk',flat=True)),[item.pk])
        scope.tables=[]
        scope.save(update_fields=['tables'])
        self.assertFalse(workflows.visible(self.project,self.user).exists())
        scope.tables=[self.table.pk]
        scope.save(update_fields=['tables'])
        role.permissions=['form.view']
        role.save(update_fields=['permissions'])
        self.assertFalse(workflows.visible(self.project,self.user).exists())

    def test_payload_excludes_other_users_and_inactive_nodes(self):
        item = self.instance()
        item.nodes = [self.node(), self.node()]
        current = WorkflowTask.objects.create(instance=item, user=self.user, position=0, kind='approval')
        WorkflowTask.objects.create(instance=item, user=self.user, position=1, kind='approval')
        WorkflowTask.objects.create(instance=item, user=self.other, position=0, kind='approval')
        payload = workflows.payload(item, self.user)
        self.assertEqual(payload['pending_tasks'], [{'id':current.pk, 'name':'review'}])
        self.assertTrue(payload['canApprove'])
        self.assertFalse(payload['canRead'])
        item.status = 'approved'
        WorkflowTask.objects.filter(pk=current.pk).update(kind='cc')
        payload = workflows.payload(item, self.user)
        self.assertFalse(payload['canApprove'])
        self.assertEqual(payload['pending_tasks'], [])
        self.assertTrue(payload['canRead'])
