from django.test import TransactionTestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from pipecloud.models import BusinessTable, Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core.data import DataContext,query
from platform_core.record_rules import formula
from platform_core.models import Department


class ControlTests(TransactionTestCase):
    def tearDown(self):
        for table in BusinessTable.objects.all():
            storage.drop_table(table)
        super().tearDown()

    def test_functions(self):
        self.assertEqual(formula('length(txt)+flag(ok)+days(end,start)',dict(txt='项目',ok=True,end='2026-01-03',start='2026-01-01')),'5')
        with self.assertRaises(ValidationError):
            formula('open(txt)',dict(txt='file'))

    def test_controls_limits_and_rollback(self):
        project=Project.objects.create(project_name='controls')
        user=get_user_model().objects.create_superuser('control_admin')
        unit=Department.objects.create(code='cx',name='施工')
        fields=[dict(key='code',label='编号',required=True,unique=True,limits=dict(min=2,max=4,format='code')),
                dict(key='cost',label='金额',type='money',limits=dict(min=0,max=20)),
                dict(key='people',label='成员',type='json',control='listing.people'),
                dict(key='unit',label='部门',type='integer',control='listing.department'),
                dict(key='sign',label='签名',type='json',control='listing.signature')]
        table=forms.save_definition(project,dict(name='测试',fields=fields))
        def payload(code,**kwargs):
            return dict(schemaRevision=1,values=dict(code=code,**kwargs))
        for invalid in [dict(cost='20.01'),dict(people=[user.pk+99]),dict(sign=[[[1001,0]]])]:
            with self.assertRaises((ValidationError,forms.TableError)):
                forms.create_rows(project,table.pk,[payload('AA'),payload('BB',**invalid)])
            self.assertFalse(table.rows.exists())
        forms.save_row(project,table.pk,payload('AA',cost='20',people=[user.pk],unit=unit.pk,sign=[[[0,0],[20,20]]]))
        data=query(DataContext(user,project),table.pk,dict(system=True))
        self.assertEqual(data['rows'][0]['directoryNames'],dict(people=user.username,unit=unit.name))
        self.assertTrue(data['rows'][0]['system']['created'])

    def test_comments_and_private_draft(self):
        from uuid import uuid4
        from .records import records
        from django.test import RequestFactory
        project=Project.objects.create(project_name='records')
        user=get_user_model().objects.create_superuser('records_admin')
        fields=[dict(key='code',label='编号',required=True,unique=True)]
        table=forms.save_definition(project,dict(name='测试',fields=fields))
        row=forms.save_row(project,table.pk,dict(schemaRevision=1,values=dict(code='A')))
        def send(body,row_id=None):
            request=RequestFactory().post('/',body,content_type='application/json')
            request.user=user
            return records(request,project.pk,table.pk,row_id)
        comment=dict(body='检查完成',request_id=str(uuid4()),revision=1)
        for _ in range(2):
            response=send(comment,row.pk)
            self.assertEqual(response.status_code,200,response.content)
            self.assertEqual(response.content.count(b'actor__username'),1)
        draft=dict(schema_revision=1,revision=0,definition=dict(name='草稿',fields=fields,layout=[]))
        self.assertEqual(send(draft).status_code,200)
        self.assertEqual(send(draft).status_code,400)
        table.refresh_from_db()
        self.assertEqual(table.name,'测试')
