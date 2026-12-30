"""Public notification contract. Resources are typed and checked again on reading."""
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.services.rbac import permissions_for
from .models import Notification
from platform_core.role_access import permission_read

API_VERSION=1


@permission_read()
def visible(user,project,resource):
    if not user or not user.is_active or not permissions_for(user,project):return False
    kind=resource.get('type');pk=resource.get('id')
    if kind=='application':return True
    if kind=='job':
        from platform_core.models import Job
        from platform_core.jobs import authorize
        from platform_core.context import Context
        from django.core.exceptions import ObjectDoesNotExist,PermissionDenied
        job=Job.objects.filter(pk=pk,project=project,actor=user).first()
        if not job:return False
        try:authorize(Context(user,project),job.kind,job.payload)
        except (ValidationError,PermissionDenied,ObjectDoesNotExist):return False
        return True
    if kind=='record':
        from platform_core.form_access import resolve
        from django.core.exceptions import ObjectDoesNotExist,PermissionDenied
        try:
            table=resolve(project,resource.get('table_id'))
            from platform_core.data_access import authorize
            authorize(project,user,table)
            return table.rows.filter(pk=pk).exists()
        except (PermissionDenied,ObjectDoesNotExist):return False
    if kind=='approval':
        from plugins.approval.api import notification_visible
        return notification_visible(project,user,pk)
    return False


def link(project,resource):
    kind=resource.get('type')
    if kind=='job':return f'/management/tasks?project_id={project.pk}&job={resource["id"]}'
    if kind=='record':return f'/apps/{project.pk}?form={resource["table_id"]}'
    if kind=='approval':return f'/workflows?project_id={project.pk}&instance={resource["id"]}'
    return f'/apps/{project.pk}'


@transaction.atomic
def notify(project,recipients,*,key,title,resource):
    if not isinstance(key,str) or not 1<=len(key)<=160 or not isinstance(title,str) or not 1<=len(title)<=200:raise ValidationError('消息标题或幂等标识无效')
    if not isinstance(resource,dict) or resource.get('type') not in {'application','job','record','approval'} or set(resource)-{'type','id','table_id'}:raise ValidationError('消息资源无效')
    if resource['type']!='application' and (type(resource.get('id'))is not int or resource['id']<1):raise ValidationError('消息资源标识无效')
    if resource['type']=='record' and (type(resource.get('table_id'))is not int or resource['table_id']<1):raise ValidationError('消息表单标识无效')
    recipients=list(recipients)
    if len(recipients)>500:raise ValidationError('单次最多 500 个接收人')
    ids=[]
    for user in recipients:
        if not visible(user,project,resource):continue
        item,created=Notification.objects.get_or_create(user=user,key=key,defaults={'project':project,'title':title,'resource':resource})
        if not created and (item.project_id!=project.pk or item.resource!=resource or item.title!=title):raise ValidationError('消息幂等标识已用于其他内容')
        ids.append(item.pk)
    return ids
