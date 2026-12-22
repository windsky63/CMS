from pipecloud.test_workflows import WorkflowTests
from django.test import TestCase
from .handlers import changed
from .models import Notification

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
