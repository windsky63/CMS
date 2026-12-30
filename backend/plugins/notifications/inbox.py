from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.services.rbac import permissions_for
from itertools import batched
from collections import defaultdict
from platform_core.role_access import permission_read, preload_grants
from .models import Notification
from .api import visible, link

KINDS = {'application','job','record','approval'}


def resource_of(item):
    return item.resource or {'type':'approval','id':item.instance_id}


def visible_items(user, items):
    from pipecloud.models import BusinessTableRow
    from platform_core.form_access import accessible
    from plugins.approval.api import visible_notification_ids

    for chunk in batched(items, 200):
        projects = {item.project_id:item.project for item in chunk}
        preload_grants(user, projects)
        groups = defaultdict(list)
        for item in chunk:
            groups[item.project_id].append((item,resource_of(item)))
        allowed = set()
        for pk, resources in groups.items():
            project = projects[pk]
            if 'project.view' not in permissions_for(user,project): continue
            records = {r['id'] for _,r in resources if r.get('type')=='record'}
            approvals = {r['id'] for _,r in resources if r.get('type')=='approval'}
            if records:
                tables = accessible(project,user)
                records = set(BusinessTableRow.objects.filter(pk__in=records,table__in=tables)
                              .values_list('table_id','pk'))
            if approvals:
                approvals = visible_notification_ids(project,user,approvals)
            jobs = {}
            for item,r in resources:
                kind, key = r.get('type'), r.get('id')
                if kind=='job' and key not in jobs:
                    # Each job handler owns its payload-specific authorization.
                    jobs[key] = visible(user,project,r)
                if (kind=='application' or (kind=='job' and jobs[key])
                        or (kind=='approval' and key in approvals)
                        or (kind=='record' and (r['table_id'],key) in records)):
                    allowed.add(item.pk)
        for item in chunk:
            if item.pk in allowed: yield item


@permission_read()
def listing(user, *, project=None, status='all', kind='all', page=1, size=20, search=''):
    if status not in {'all','unread','read'} or kind not in KINDS | {'all'} or page<1 or not 1<=size<=100:
        raise ValidationError('消息筛选或分页参数无效')
    query=Notification.objects.filter(user=user).select_related('project').order_by('-created_at','-id')
    if project is not None:query=query.filter(project=project)
    rows=[];total=unread=0
    for item in visible_items(user,query.iterator(chunk_size=200)):
        resource=resource_of(item)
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
@permission_read()
def mark(user, body, *, project=None):
    if not isinstance(body,dict):raise ValidationError('请求无效')
    ids=body.get('ids',[body.get('id')]);read=body.get('read',True)
    if not isinstance(ids,list) or not 1<=len(ids)<=100 or any(type(pk)is not int or pk<1 for pk in ids) or len(ids)!=len(set(ids)) or type(read)is not bool:
        raise ValidationError('消息标识或已读状态无效')
    query=Notification.objects.select_for_update().select_related('project').filter(user=user,pk__in=ids)
    if project is not None:query=query.filter(project=project)
    items=list(query)
    if len(items)!=len(ids):raise Notification.DoesNotExist()
    if len(list(visible_items(user,items))) != len(items):raise Notification.DoesNotExist()
    query.update(read=read)
