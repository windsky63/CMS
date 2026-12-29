from django.contrib.auth import get_user_model
from django.test import TransactionTestCase
from django.utils import timezone
from pipecloud.models import Project
from pipecloud.services import business_tables as forms, business_table_storage as storage
from platform_core import jobs
from platform_core.context import Context
from .models import Notification


class ReminderTests(TransactionTestCase):
    def test_retry_is_deduplicated(self):
        user=get_user_model().objects.create_superuser('reminder_admin')
        project=Project.objects.create(project_name='reminders')
        table=forms.save_definition(project,dict(name='证书',fields=[
            dict(key='code',label='编号',unique=True,required=True),
            dict(key='expire',label='到期日',type='date')]))
        try:
            forms.save_row(project,table.pk,dict(schemaRevision=1,values=dict(code='A',expire=timezone.localdate().isoformat())))
            payload=dict(table_id=table.pk,date='expire',days=2)
            for _ in range(2):
                job=jobs.enqueue(Context(user,project),'notifications.remind',payload)
                claimed=jobs.claim()
                jobs.execute(claimed.pk,claimed.lease_token)
                job.refresh_from_db()
                self.assertEqual(job.status,'succeeded',job.message)
            self.assertEqual(Notification.objects.filter(user=user,key__startswith='rule.').count(),1)
        finally:
            storage.drop_table(table)

    def test_action_cycle_stops_and_definition_is_pinned(self):
        from django.core.exceptions import ValidationError
        from platform_core.models import FormBehavior
        user=get_user_model().objects.create_superuser('action_admin')
        project=Project.objects.create(project_name='actions')
        table=forms.save_definition(project,dict(name='单据',fields=[dict(key='code',label='编号',unique=True,required=True)]))
        try:
            row=forms.save_row(project,table.pk,dict(schemaRevision=1,values=dict(code='A')))
            behavior=FormBehavior.objects.create(table=table,transitions={
                'finish':{'from':['draft'],'to':'done','permission':'form.record.edit'},
                'reset':{'from':['done'],'to':'draft','permission':'form.record.edit'}})
            ctx=Context(user,project)
            payload=dict(table_id=table.pk,filter=dict(field='code',op='eq',value='A'),schema_revision=1,behavior_revision=1)
            for action,count in [('finish',1),('reset',0)]:
                job=jobs.enqueue(ctx,'notifications.remind',dict(payload,action=action))
                claimed=jobs.claim()
                jobs.execute(claimed.pk,claimed.lease_token)
                job.refresh_from_db()
                self.assertEqual(job.status,'succeeded',job.message)
                self.assertEqual(job.result['changed'],count)
            row.refresh_from_db()
            self.assertEqual(row.platform_metadata.state,'done')
            behavior.revision+=1
            behavior.save()
            with self.assertRaises(ValidationError):
                jobs.enqueue(ctx,'notifications.remind',dict(payload,action='reset'))
        finally:
            storage.drop_table(table)
