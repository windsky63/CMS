"""Public approval contract v1. Read snapshots without exposing ORM mutations."""
def process_timeouts():
    from .services.timeouts import process
    return process()

def notification_snapshot(instance_id):
    from pipecloud.models import WorkflowInstance
    instance = WorkflowInstance.objects.select_related('row__table').get(pk=instance_id)
    return {
        'instance_id': instance.pk, 'project_id': instance.row.table.project_id,
        'title': instance.title, 'status': instance.status, 'starter_id': instance.starter_id,
        'tasks': list(instance.tasks.filter(status='pending').values('id', 'user_id')),
    }


def visible_notification_ids(project, user, instance_ids):
    from .services.workflows import visible
    return set(visible(project,user).filter(pk__in=instance_ids).values_list('pk',flat=True))


def notification_visible(project,user,instance_id):
    return instance_id in visible_notification_ids(project,user,[instance_id])
