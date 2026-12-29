import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase,Client
from django.utils import timezone
from pipecloud.models import Project,BusinessTable,BusinessTableRow,AccessRole,UserProjectRole
from pipecloud.services import business_tables,business_table_storage
from . import form_collections as service
from .context import Context
from .models import FormCollectionLink,FormCollectionSubmission,RecordRevision


class FormCollectionTests(TransactionTestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_superuser('publisher')
        self.project=Project.objects.create(project_name='Collection app')
        self.other=Project.objects.create(project_name='Other app')
        self.table=business_tables.save_definition(self.project,{'name':'Requests','fields':[
            {'key':'code','label':'编号','type':'text','required':True,'unique':True},
            {'key':'day','label':'日期','type':'date'},
        ]})
        self.ctx=Context(self.owner,self.project)
        self.manager=f'/api/pipecloud/platform/form-collections/?project_id={self.project.pk}'
        self.client.force_login(self.owner)

    def tearDown(self):
        for table in BusinessTable.objects.all():business_table_storage.drop_table(table)
        super().tearDown()

    def create(self,**extra):
        result=self.client.post(self.manager,{'table_id':self.table.pk,'name':'External request',**extra},content_type='application/json')
        self.assertEqual(result.status_code,200,result.content)
        link=result.json()['link']
        self.public=f"/api/pipecloud/platform/form-collections/public/{link['path'].split('/')[-1]}/"
        return link

    def body(self,code='A'):
        return {'schemaRevision':self.table.revision,'values':{'code':code,'day':'2026-12-25'},'request_key':'802dc0b0-b0e8-4f56-a341-f36d04307358'}

    def test_serial_is_private_and_retry_does_not_renumber(self):
        self.table=business_tables.save_definition(self.project,dict(name='External',fields=[
            dict(key='sn',label='流水号',serial={}),
            dict(key='code',label='编号',initial=dict(mode='fixed',value='draft'))]))
        self.create()
        guest=Client()
        fields=guest.get(self.public).json()['fields']
        self.assertEqual([f['key'] for f in fields],['code'])
        self.assertEqual(fields[0]['initial']['value'],'draft')
        body={**self.body(),'values':{}}
        for _ in range(2):
            result=guest.post(self.public,body,content_type='application/json')
            self.assertEqual(result.status_code,200,result.content)
        self.assertEqual(self.table.rows.get().values,{'sn':'0001','code':'draft'})

    def test_anonymous_create_only_validation_and_idempotency(self):
        self.create();guest=Client()
        schema=guest.get(self.public)
        self.assertEqual(schema.status_code,200,schema.content)
        self.assertNotIn('rows',schema.json());self.assertNotIn('permissions',schema.json())
        self.assertNotIn('table_id',schema.json())
        response=guest.post(self.public,self.body(),content_type='application/json')
        self.assertEqual(response.status_code,200,response.content)
        self.assertEqual(response.json(),{'submitted':True})
        self.assertEqual(guest.post(self.public,self.body(),content_type='application/json').status_code,200)
        self.assertEqual(BusinessTableRow.objects.count(),1)
        self.assertEqual(FormCollectionLink.objects.get().submission_count,1)
        self.assertTrue(RecordRevision.objects.get().source.startswith('public_form:'))
        body=self.body('B');body['request_key']='62b4b649-eaa7-41c8-b7ec-c49cdf2caa0d';body['values']['day']='2026-02-31'
        self.assertEqual(guest.post(self.public,body,content_type='application/json').status_code,400)
        self.assertEqual(BusinessTableRow.objects.count(),1)
        self.assertEqual(guest.delete(self.public).status_code,405)
        self.assertNotEqual(guest.get(self.manager).status_code,200)

    def test_disabled_expired_and_revoked_publisher_links_reject(self):
        link=self.create();guest=Client()
        path=f"/api/pipecloud/platform/form-collections/{link['id']}/?project_id={self.project.pk}"
        self.assertEqual(self.client.patch(path,json.dumps({'enabled':False,'revision':link['revision']}),content_type='application/json').status_code,200)
        self.assertEqual(guest.get(self.public).status_code,403)
        self.assertEqual(guest.post(self.public,self.body(),content_type='application/json').status_code,403)
        FormCollectionLink.objects.update(enabled=True,expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(guest.get(self.public).status_code,403)
        FormCollectionLink.objects.update(expires_at=None)
        self.owner.is_active=False;self.owner.save()
        self.assertEqual(guest.post(self.public,self.body(),content_type='application/json').status_code,403)
        self.assertFalse(BusinessTableRow.objects.exists())

    def test_scope_conflicts_and_extra_fields_are_rejected(self):
        link=self.create();guest=Client()
        path=f"/api/pipecloud/platform/form-collections/{link['id']}/?project_id={self.other.pk}"
        self.assertEqual(self.client.patch(path,json.dumps({'enabled':False,'revision':link['revision']}),content_type='application/json').status_code,404)
        body=self.body();body['values']['hidden']='x'
        self.assertEqual(guest.post(self.public,body,content_type='application/json').status_code,400)
        body=self.body();body['schemaRevision']+=1
        self.assertEqual(guest.post(self.public,body,content_type='application/json').status_code,400)
        self.assertFalse(FormCollectionSubmission.objects.exists())

    def test_current_permissions_are_rechecked_and_csrf_remains_required(self):
        self.create();publisher=get_user_model().objects.create_user('scoped-publisher')
        role=AccessRole.objects.create(name='Publisher',permissions=['project.view','project.edit','form.view','form.design','form.record.create'])
        UserProjectRole.objects.create(user=publisher,project=self.project,role=role)
        FormCollectionLink.objects.update(created_by=publisher)
        guest=Client(enforce_csrf_checks=True)
        self.assertEqual(guest.post(self.public,self.body(),content_type='application/json').status_code,403)
        token=guest.get('/api/pipecloud/accounts/csrf/').json()['token']
        self.assertEqual(guest.post(self.public,self.body(),content_type='application/json',HTTP_X_CSRFTOKEN=token).status_code,200)
        role.permissions.remove('form.record.create');role.save()
        self.assertEqual(Client().get(self.public).status_code,403)

    def test_required_internal_fields_prevent_publishing(self):
        fields=self.table.fields
        fields.append({'key':'person','label':'负责人','type':'member','required':True,'unique':False})
        self.table.fields=fields;self.table.save()
        result=self.client.post(self.manager,{'table_id':self.table.pk,'name':'Rejected'},content_type='application/json')
        self.assertEqual(result.status_code,400,result.content)
        self.assertFalse(FormCollectionLink.objects.exists())

    def test_link_tokens_are_hidden_outside_the_designers_form_scope(self):
        first=self.create()
        other_table=business_tables.save_definition(self.project,{'name':'Second','fields':[{'key':'code','label':'Code','type':'text','required':True,'unique':True}]})
        second=service.save(self.ctx,{'table_id':other_table.pk,'name':'Second link'})
        user=get_user_model().objects.create_user('limited-designer')
        viewer=AccessRole.objects.create(name='All forms viewer',permissions=['project.view','form.view'])
        designer=AccessRole.objects.create(name='Second designer',permissions=['project.edit','form.design','form.record.create'])
        for role in (viewer,designer):UserProjectRole.objects.create(user=user,project=self.project,role=role)
        from .models import RoleApplicationAccess
        RoleApplicationAccess.objects.create(role=designer,project=self.project,tables=[other_table.pk])
        self.client.force_login(user)
        result=self.client.get(self.manager)
        self.assertEqual(result.status_code,200,result.content)
        self.assertEqual([link['id'] for link in result.json()['links']],[second['id']])
        path=f"/api/pipecloud/platform/form-collections/{first['id']}/?project_id={self.project.pk}"
        self.assertEqual(self.client.patch(path,json.dumps({'enabled':False,'revision':first['revision']}),content_type='application/json').status_code,403)

    def test_throttle_and_expiry_configuration_do_not_write_partial_rows(self):
        response=self.client.post(self.manager,{'table_id':self.table.pk,'name':'Expired','expires_at':(timezone.now()-timedelta(days=1)).isoformat()},content_type='application/json')
        self.assertEqual(response.status_code,400)
        self.create()
        with self.settings(PUBLIC_FORM_SUBMISSIONS_PER_MINUTE=0):
            self.assertEqual(Client().post(self.public,self.body(),content_type='application/json').status_code,400)
        self.assertFalse(BusinessTableRow.objects.exists())
        self.assertFalse(FormCollectionSubmission.objects.exists())
        self.assertEqual(FormCollectionLink.objects.get().submission_count,0)
