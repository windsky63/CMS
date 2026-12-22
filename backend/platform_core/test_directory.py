from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied,ValidationError
from django.test import TransactionTestCase
from pipecloud.models import Project,AccessRole,UserProjectRole,BusinessTable,WorkflowTask
from pipecloud.services import business_tables as forms,business_table_storage as storage
from .context import Context
from .data import DataContext,write,query
from .form_access import set_share
from .models import Department,ApplicationPerson,Dictionary,DirectoryAudit
from . import directory


class DirectoryTests(TransactionTestCase):
    def setUp(self):
        users=get_user_model()
        self.admin=users.objects.create_superuser('directory_admin','','Test-password-849372')
        self.editor=users.objects.create_user('directory_editor',first_name='工程员')
        self.manager=users.objects.create_user('department_manager',first_name='负责人')
        self.outsider=users.objects.create_user('outside_person')
        self.project=Project.objects.create(project_name='组织测试')
        self.other=Project.objects.create(project_name='其他应用')
        self.role=AccessRole.objects.create(name='组织编辑',permissions=['project.view','project.edit','form.view','form.design','form.record.create','form.record.edit','workflow.design','workflow.start'])
        self.viewer_role=AccessRole.objects.create(name='查看',permissions=['form.view'])
        UserProjectRole.objects.create(user=self.editor,project=self.project,role=self.role)
        UserProjectRole.objects.create(user=self.manager,project=self.project,role=self.viewer_role)
        UserProjectRole.objects.create(user=self.outsider,project=self.other,role=self.role)
        self.ctx=Context(self.editor,self.project);self.adminctx=Context(self.admin,self.project)
        self.client.force_login(self.editor)

    def tearDown(self):
        for table in BusinessTable.objects.all():storage.drop_table(table)
        super().tearDown()

    def department(self,**changes):
        return directory.save_department(self.ctx,{'code':'engineering','name':'工程部','manager_id':self.manager.pk,**changes})

    def dictionary(self,ctx=None,**changes):
        return directory.save_dictionary(ctx or self.ctx,{'code':'unit','name':'单位','scope':'application','items':[{'key':'m','label':'米'},{'key':'kg','label':'千克'}],**changes})

    def table(self,item=None):
        return forms.save_definition(self.project,{'name':'业务表','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'owner','label':'负责人','type':'member'},
            *([{'key':'unit','label':'单位','type':'dictionary','dictionary':{'scope':'global' if item.project_id is None else 'application','code':item.code}}] if item else [])]})

    def row(self,table,code='A',**values):
        return write(DataContext(self.editor,self.project),table.pk,{'schemaRevision':table.revision,'values':{'code':code,**values}})

    def test_directory_member_scope_uses_roles_and_never_grants_access(self):
        department=self.department()
        directory.place(self.ctx,self.editor.pk,department.pk,0)
        result=directory.catalog(self.ctx)
        self.assertNotIn(self.outsider.pk,[person['id'] for person in result['members']])
        with self.assertRaises(ValidationError):directory.place(self.ctx,self.outsider.pk,department.pk,0)
        with self.assertRaises(PermissionDenied):directory.catalog(Context(self.outsider,self.project))
        with self.assertRaises(PermissionDenied):directory.save_department(Context(self.manager,self.project),{'code':'bad','name':'无权'})
        self.assertFalse(UserProjectRole.objects.filter(user=self.outsider,project=self.project).exists())

    def test_department_cycles_scope_and_optimistic_update(self):
        parent=self.department();child=self.department(code='child',name='子部门',parent_id=parent.pk)
        with self.assertRaises(ValidationError):directory.save_department(self.ctx,{'code':parent.code,'name':parent.name,'parent_id':child.pk,'revision':parent.revision},parent.pk)
        parent.refresh_from_db();self.assertIsNone(parent.parent_id)
        foreign=directory.save_department(Context(self.outsider,self.other),{'code':'foreign','name':'其他'})
        with self.assertRaises(Department.DoesNotExist):self.department(code='bad',parent_id=foreign.pk)
        with self.assertRaises(ValidationError):directory.delete_department(self.ctx,parent.pk,parent.revision)
        with self.assertRaises(ValidationError):directory.save_department(self.ctx,{'code':child.code,'name':'过期','revision':0},child.pk)

    def test_former_person_can_be_unassigned_without_regranting_roles(self):
        department=self.department();directory.place(self.ctx,self.manager.pk,department.pk,0)
        UserProjectRole.objects.filter(user=self.manager,project=self.project).delete()
        result=directory.catalog(self.ctx)
        former=next(person for person in result['members'] if person['id']==self.manager.pk)
        self.assertFalse(former['eligible'])
        directory.place(self.ctx,self.manager.pk,None,former['revision'])
        self.assertIsNone(ApplicationPerson.objects.get(user=self.manager).department_id)
        self.assertFalse(UserProjectRole.objects.filter(user=self.manager).exists())

    def test_global_dictionary_and_local_isolation(self):
        with self.assertRaises(PermissionDenied):self.dictionary(scope='global')
        public=self.dictionary(self.adminctx,scope='global')
        local=self.dictionary()
        other=self.dictionary(Context(self.outsider,self.other))
        self.assertNotEqual(local.pk,other.pk)
        self.assertEqual(directory.dictionary(self.other,{'scope':'global','code':'unit'}).pk,public.pk)
        with self.assertRaises(PermissionDenied):directory.save_dictionary(Context(self.outsider,self.other),{'revision':local.revision},local.pk,delete=True)

    def test_dictionary_stable_keys_disabled_history_and_form_binding(self):
        item=self.dictionary();table=self.table(item)
        row=self.row(table,unit='m')
        body=directory.dictionary_payload(item);body['items'][0]['active']=False
        item=directory.save_dictionary(self.ctx,body,item.pk)
        with self.assertRaises(ValidationError):self.row(table,'B',unit='m')
        updated=write(DataContext(self.editor,self.project),table.pk,{'schemaRevision':1,'revision':row['revision'],'values':{'code':'A-new'}},row['id'])
        self.assertEqual(updated['values']['unit'],'m')
        choices=query(DataContext(self.editor,self.project),table.pk)['table']['fields'][-1]['options']
        self.assertTrue(choices[0]['props']['disabled'])
        body=directory.dictionary_payload(item);body['items']=body['items'][1:]
        with self.assertRaises(ValidationError):directory.save_dictionary(self.ctx,body,item.pk)
        with self.assertRaises(ValidationError):directory.save_dictionary(self.ctx,{'revision':item.revision},item.pk,delete=True)
        self.assertTrue(DirectoryAudit.objects.filter(kind='dictionary').exists())

    def test_person_field_validates_active_owner_members_and_retains_history(self):
        table=self.table();row=self.row(table,owner=self.manager.pk)
        self.assertEqual(query(DataContext(self.editor,self.project),table.pk)['rows'][0]['memberNames']['owner'],'负责人')
        with self.assertRaises(ValidationError):self.row(table,'outside',owner=self.outsider.pk)
        self.manager.is_active=False;self.manager.save()
        write(DataContext(self.editor,self.project),table.pk,{'schemaRevision':1,'revision':row['revision'],'values':{'code':'retained'}},row['id'])
        with self.assertRaises(ValidationError):self.row(table,'new',owner=self.manager.pk)

    def test_shared_form_picker_stays_in_owner_application(self):
        item=self.dictionary();table=self.table(item)
        self.dictionary(Context(self.outsider,self.other),items=[{'key':'other','label':'其他应用选项'}])
        set_share(self.project,self.admin,table.pk,{'project_id':self.other.pk,'mode':'write','revision':0})
        consumer=Context(self.outsider,self.other)
        choices=directory.picker(consumer,table.pk,'owner')
        self.assertIn(self.manager.pk,[person['id'] for person in choices['members']])
        self.assertNotIn(self.outsider.pk,[person['id'] for person in choices['members']])
        ctx=DataContext(self.outsider,self.other)
        self.assertEqual(query(ctx,table.pk)['table']['fields'][-1]['options'][0]['value'],'m')
        write(ctx,table.pk,{'schemaRevision':1,'values':{'code':'shared','unit':'m','owner':self.manager.pk}})
        with self.assertRaises(ValidationError):write(ctx,table.pk,{'schemaRevision':1,'values':{'code':'invalid','unit':'other'}})
        set_share(self.project,self.admin,table.pk,{'project_id':self.other.pk,'mode':'read','revision':1})
        with self.assertRaises(PermissionDenied):directory.picker(consumer,table.pk,'owner')

    def test_approval_dynamic_manager_uses_start_snapshot(self):
        from plugins.approval.services import workflows
        department=self.department();directory.place(self.ctx,self.editor.pk,department.pk,0)
        table=self.table();first=self.row(table,'first');second=self.row(table,'second')
        definition=workflows.publish(self.project,self.editor,{'table_id':table.pk,'name':'主管审核','nodes':[{'name':'审核','kind':'approval','mode':'all','assignee':{'type':'starter_manager'}}]})
        one=workflows.start(self.project,self.editor,{'row_id':first['id'],'row_revision':first['revision']})
        self.assertEqual(one.nodes[0]['users'],[self.manager.pk])
        directory.save_department(self.ctx,{'code':department.code,'name':department.name,'manager_id':self.editor.pk,'revision':department.revision},department.pk)
        two=workflows.start(self.project,self.editor,{'row_id':second['id'],'row_revision':second['revision']})
        self.assertEqual(two.nodes[0]['users'],[self.editor.pk])
        self.assertEqual(WorkflowTask.objects.get(instance=one).user_id,self.manager.pk)
        self.assertEqual(definition.nodes[0]['assignee']['type'],'starter_manager')

    def test_approval_rejects_unassigned_starter_and_unavailable_manager(self):
        from plugins.approval.services import workflows
        table=self.table();row=self.row(table)
        workflows.publish(self.project,self.editor,{'table_id':table.pk,'name':'主管审核','nodes':[{'name':'审核','kind':'approval','mode':'all','assignee':{'type':'starter_manager'}}]})
        with self.assertRaises(ValidationError):workflows.start(self.project,self.editor,{'row_id':row['id'],'row_revision':row['revision']})

    def test_department_used_by_flow_cannot_be_deleted(self):
        from plugins.approval.services import workflows
        department=self.department();table=self.table()
        definition=workflows.publish(self.project,self.editor,{'table_id':table.pk,'name':'部门审核','nodes':[{'name':'审核','kind':'approval','mode':'all','assignee':{'type':'department_manager','department_code':department.code.upper()}}]})
        self.assertEqual(definition.nodes[0]['assignee']['department_code'],department.code)
        with self.assertRaises(ValidationError):directory.delete_department(self.ctx,department.pk,department.revision)

    def test_dictionary_reference_is_canonical_and_protected(self):
        item=self.dictionary();table=self.table(item)
        fields=[dict(field) for field in table.fields];fields[-1]['dictionary']={'scope':'application','code':item.code.upper()}
        table=forms.save_definition(self.project,{'name':table.name,'fields':fields,'revision':table.revision},table.pk)
        self.assertEqual(table.fields[-1]['dictionary']['code'],item.code)
        with self.assertRaises(ValidationError):directory.save_dictionary(self.ctx,{'revision':item.revision},item.pk,delete=True)

    def test_http_permissions_scopes_and_schema_dictionary_options(self):
        url=f'/api/pipecloud/platform/directory/?project_id={self.project.pk}'
        self.assertEqual(self.client.get(url).status_code,200)
        self.client.force_login(self.outsider);self.assertEqual(self.client.get(url).status_code,403)
        self.client.force_login(self.manager)
        url=f'/api/pipecloud/platform/directory/departments/?project_id={self.project.pk}'
        self.assertEqual(self.client.post(url,{'code':'bad','name':'无权'},content_type='application/json').status_code,403)
