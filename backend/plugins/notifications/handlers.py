from platform_core.events import subscribe

def changed(instance_id, revision, snapshot=None):
    from plugins.approval.api import notification_snapshot
    from .models import Notification
    snapshot = snapshot or notification_snapshot(instance_id)
    defaults = dict(project_id=snapshot['project_id'], instance_id=instance_id, title=snapshot['title'])
    for task in snapshot['tasks']:
        Notification.objects.get_or_create(user_id=task['user_id'], key=f"approval.task.{task['id']}", defaults=defaults)
    if snapshot['status'] != 'running':
        Notification.objects.get_or_create(user_id=snapshot['starter_id'], key=f'approval.finished.{instance_id}', defaults=defaults)


def setup():
    subscribe('approval.changed', 'notifications.approval', changed)
    for status in ('succeeded','failed','cancelled'):
        subscribe('job.'+status,'notifications.job.'+status,job_changed)
    subscribe('notification.requested','notifications.request',requested)


def job_changed(job_id,project_id,actor_id):
    from platform_core.models import Job
    from .api import notify
    job=Job.objects.select_related('project','actor').filter(pk=job_id,project_id=project_id,actor_id=actor_id).first()
    if not job:return
    names={'succeeded':'已完成','failed':'失败','cancelled':'已取消'}
    notify(job.project,[job.actor],key=f'job.{job.pk}.{job.status}',title=f'{job.title[:180]} · {names.get(job.status,job.status)}',resource={'type':'job','id':job.pk})


def requested(project_id,user_ids,key,title,resource):
    from django.contrib.auth import get_user_model
    from pipecloud.models import Project
    from .api import notify
    notify(Project.objects.get(pk=project_id),get_user_model().objects.filter(pk__in=user_ids),key=key,title=title,resource=resource)
