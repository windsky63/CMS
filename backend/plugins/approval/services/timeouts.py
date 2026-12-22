"""Durable deadline reminders. A timeout never silently approves a record."""
from django.db import transaction
from django.utils import timezone
from pipecloud.models import Project,WorkflowTask
from platform_core.events import publish


def process():
    count=0
    ids=list(WorkflowTask.objects.filter(status='pending',kind='approval',instance__status='running',due_at__lte=timezone.now(),reminded_at__isnull=True).order_by('due_at').values_list('id',flat=True)[:500])
    for pk in ids:
        with transaction.atomic():
            task=WorkflowTask.objects.select_related('instance__row__table','instance__starter').filter(pk=pk).first()
            if not task:continue
            project=task.instance.row.table.project
            Project.objects.select_for_update().get(pk=project.pk)
            task.refresh_from_db()
            if task.reminded_at or task.status!='pending' or task.instance.status!='running':continue
            publish('notification.requested',project_id=project.pk,user_ids=list({task.user_id,task.instance.starter_id}),key=f'approval.overdue.{task.pk}',title=f'审批超时待处理 · {task.instance.title[:160]}',resource={'type':'approval','id':task.instance_id})
            task.reminded_at=timezone.now();task.save(update_fields=['reminded_at']);count+=1
    return count
