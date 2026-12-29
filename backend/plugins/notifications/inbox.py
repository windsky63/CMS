from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.services.rbac import permissions_for
from .models import Notification
from .api import visible, link

KINDS = {'application','job','record','approval'}


def resource_of(item):
    return item.resource or {'type':'approval','id':item.instance_id}


def listing(user, *, project=None, status='all', kind='all', page=1, size=20, search=''):
    if status not in {'all','unread','read'} or kind not in KINDS | {'all'} or page<1 or not 1<=size<=100:
        raise ValidationError('消息筛选或分页参数无效')
    query=Notification.objects.filter(user=user).select_related('project').order_by('-created_at','-id')
    if project is not None:query=query.filter(project=project)
    rows=[];total=unread=0;cache={};applications={}
    for item in query.iterator(chunk_size=200):
        if item.project_id not in applications:applications[item.project_id]='project.view' in permissions_for(user,item.project)
        if not applications[item.project_id]:continue
        resource=resource_of(item)
        cache_key=(item.project_id,resource.get('type'),resource.get('table_id'),resource.get('id'))
        if cache_key not in cache:cache[cache_key]=visible(user,item.project,resource)
        if not cache[cache_key]:continue
        unread+=int(not item.read)
        if status=='unread' and item.read or status=='read' and not item.read:continue
        if kind!='all' and resource.get('type')!=kind:continue
        if search and search.casefold() not in item.title.casefold():continue
        if (page-1)*size<=total<page*size:
            rows.append({'id':item.pk,'title':item.title,'instance_id':item.instance_id,'read':item.read,'created_at':item.created_at,
                         'link':link(item.project,resource),'category':resource.get('type'),'project_id':item.project_id,'project_name':item.project.project_name})
        total+=1
    return {'rows':rows,'unread':unread,'total':total,'page':page,'page_size':size}


@transaction.atomic
def mark(user, body, *, project=None):
    if not isinstance(body,dict):raise ValidationError('请求无效')
    ids=body.get('ids',[body.get('id')]);read=body.get('read',True)
    if not isinstance(ids,list) or not 1<=len(ids)<=100 or any(type(pk)is not int or pk<1 for pk in ids) or len(ids)!=len(set(ids)) or type(read)is not bool:
        raise ValidationError('消息标识或已读状态无效')
    query=Notification.objects.select_for_update().select_related('project').filter(user=user,pk__in=ids)
    if project is not None:query=query.filter(project=project)
    items=list(query)
    if len(items)!=len(ids):raise Notification.DoesNotExist()
    applications={};resources={}
    for item in items:
        if item.project_id not in applications:
            applications[item.project_id]='project.view' in permissions_for(user,item.project)
        if not applications[item.project_id]:raise Notification.DoesNotExist()
        resource=resource_of(item)
        key=(item.project_id,resource.get('type'),resource.get('table_id'),resource.get('id'))
        if key not in resources:resources[key]=visible(user,item.project,resource)
        if not resources[key]:raise Notification.DoesNotExist()
    query.update(read=read)
