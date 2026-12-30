from pipecloud.test_workflows import WorkflowTests
from django.test import TestCase
from .handlers import changed
from .models import Notification


class MessageCenterTests(TestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        from pipecloud.models import Project,AccessRole,UserProjectRole
        self.user=get_user_model().objects.create_user('message-owner')
        self.foreign=get_user_model().objects.create_user('message-other')
        self.app=Project.objects.create(project_name='消息应用')
        self.other=Project.objects.create(project_name='另一个消息应用')
        self.role=AccessRole.objects.create(name='消息成员',permissions=['project.view'])
        for app in [self.app,self.other]:UserProjectRole.objects.create(user=self.user,project=app,role=self.role)
        self.own=[]
        for index in range(25):self.own.append(Notification.objects.create(project=self.app,user=self.user,key=f'own.{index}',title=f'通知 {index}',resource={'type':'application'},read=index<2))
        Notification.objects.create(project=self.other,user=self.user,key='other-app',title='其他应用消息',resource={'type':'application'})
        self.private=Notification.objects.create(project=self.app,user=self.foreign,key='private',title='其他用户私信',resource={'type':'application'})
        Notification.objects.create(project=self.app,user=self.user,key='invisible',title='无权访问的记录',resource={'type':'record','table_id':999999,'id':1})
        self.client.force_login(self.user)
        self.url='/api/pipecloud/platform/notifications/inbox/'

    def test_global_pagination_and_read_filters_exclude_invisible_and_foreign_messages(self):
        data=self.client.get(self.url).json()
        self.assertEqual(data['total'],26);self.assertEqual(data['unread'],24);self.assertEqual(len(data['rows']),20)
        self.assertNotIn('其他用户私信',[row['title'] for row in data['rows']])
        self.assertEqual(len(self.client.get(self.url,{'page':2}).json()['rows']),6)
        read=self.client.get(self.url,{'project_id':self.app.pk,'status':'read','category':'application'}).json()
        self.assertEqual(read['total'],2)
        searched=self.client.get(self.url,{'search':'通知 24'}).json()
        self.assertEqual(searched['total'],1)

    def test_bulk_read_is_atomic_and_supports_unread(self):
        row=self.own[-1]
        result=self.client.patch(self.url,{'ids':[row.pk,self.private.pk]},content_type='application/json')
        self.assertEqual(result.status_code,404);row.refresh_from_db();self.assertFalse(row.read)
        self.assertEqual(self.client.patch(self.url,{'ids':[row.pk],'read':True},content_type='application/json').status_code,200)
        row.refresh_from_db();self.assertTrue(row.read)
        self.assertEqual(self.client.patch(self.url,{'id':row.pk,'read':False},content_type='application/json').status_code,200)
        row.refresh_from_db();self.assertFalse(row.read)

    def test_record_visibility_is_batched_and_checked_again_on_mark(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from pipecloud.models import BusinessTable, BusinessTableRow
        from .inbox import listing, mark
        table=BusinessTable.objects.create(project=self.app,name='Messages',fields=[])
        self.role.permissions.append('form.view')
        self.role.save()
        def add(index):
            row=BusinessTableRow.objects.create(table=table,values={})
            return Notification.objects.create(project=self.app,user=self.user,key=f'row.{index}',
                title=str(index),resource={'type':'record','table_id':table.pk,'id':row.pk})
        first=add(0)
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(listing(self.user,kind='record')['total'],1)
        for index in range(1,20): add(index)
        with CaptureQueriesContext(connection) as many:
            self.assertEqual(listing(self.user,kind='record')['total'],20)
        self.assertEqual(len(one),len(many))
        self.role.permissions=['project.view']
        self.role.save()
        with self.assertRaises(Notification.DoesNotExist): mark(self.user,{'id':first.pk})
        self.assertEqual(listing(self.user,kind='record')['total'],0)

    def test_revoked_application_and_guest_access(self):
        from pipecloud.models import UserProjectRole
        UserProjectRole.objects.filter(user=self.user,project=self.other).delete()
        self.assertEqual(self.client.get(self.url).json()['total'],25)
        self.assertEqual(self.client.get(self.url,{'project_id':self.other.pk}).status_code,403)
        self.assertEqual(self.client.get(self.url,{'page':0}).status_code,400)
        self.client.logout();self.assertEqual(self.client.get(self.url).status_code,401)

class NotificationTests(WorkflowTests):
    def setUp(self):
        super().setUp()
        from pipecloud.models import AccessRole
        role=AccessRole.objects.get(name='审批成员')
        role.permissions=[*role.permissions,'project.view'];role.save()
    def test_event_notifications_are_idempotent_and_scoped(self):
        self.publish()
        with self.captureOnCommitCallbacks(execute=True):instance=self.start()
        self.assertEqual(Notification.objects.count(),2)
        changed(instance.pk,1)
        self.assertEqual(Notification.objects.count(),2)
        self.client.force_login(self.b)
        url=f'/api/pipecloud/notifications/?project_id={self.project.pk}'
        rows=self.client.get(url).json()['rows'];self.assertEqual(len(rows),1)
        foreign=Notification.objects.exclude(user=self.b).first()
        self.assertEqual(self.client.patch(url,{'id':foreign.pk},content_type='application/json').status_code,404)

    def test_public_api_is_idempotent_and_hides_revoked_resources(self):
        from .api import notify
        from django.core.exceptions import ValidationError
        from pipecloud.models import UserProjectRole
        first=notify(self.project,[self.b],key='generic.once',title='业务提醒',resource={'type':'application'})
        self.assertEqual(first,notify(self.project,[self.b],key='generic.once',title='业务提醒',resource={'type':'application'}))
        with self.assertRaises(ValidationError):notify(self.project,[self.b],key='generic.once',title='冲突消息',resource={'type':'application'})
        self.client.force_login(self.b)
        url=f'/api/pipecloud/notifications/?project_id={self.project.pk}'
        self.assertEqual(self.client.get(url).json()['rows'][0]['link'],f'/apps/{self.project.pk}')
        UserProjectRole.objects.filter(user=self.b,project=self.project).delete()
        self.assertEqual(self.client.get(url).status_code,403)

    def test_job_event_generates_private_notification(self):
        from platform_core.models import Job
        from django.utils import timezone
        from .handlers import job_changed
        job=Job.objects.create(project=self.project,actor=self.b,kind='platform.export_csv',title='导出结果',payload={'table_id':self.table.pk},status='succeeded',run_after=timezone.now())
        job_changed(job.pk,self.project.pk,self.b.pk)
        job_changed(job.pk,self.project.pk,self.b.pk)
        item=Notification.objects.get(user=self.b)
        self.assertEqual(item.resource,{'type':'job','id':job.pk})
        self.client.force_login(self.b)
        self.assertIn(f'job={job.pk}',self.client.get(f'/api/pipecloud/notifications/?project_id={self.project.pk}').json()['rows'][0]['link'])
