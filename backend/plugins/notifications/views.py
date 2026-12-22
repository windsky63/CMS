import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.services.rbac import permissions_for
from pipecloud.models import Project
from .models import Notification

@require_http_methods(['GET','PATCH'])
def inbox(request):
    if not request.user.is_authenticated or not request.user.is_active:return JsonResponse({'error':'请先登录'},status=401)
    try: project=Project.objects.get(pk=int(request.GET.get('project_id','')))
    except (ValueError,Project.DoesNotExist):return JsonResponse({'error':'应用不存在'},status=404)
    if not permissions_for(request.user,project):return JsonResponse({'error':'没有应用权限'},status=403)
    query=Notification.objects.filter(project=project,user=request.user)
    if request.method=='PATCH':
        try:
            body=json.loads(request.body)
            if not isinstance(body,dict) or type(body.get('id')) is not int:raise ValueError()
            if not query.filter(pk=body['id']).update(read=True):return JsonResponse({'error':'消息不存在'},status=404)
        except (ValueError,TypeError):return JsonResponse({'error':'请求无效'},status=400)
    from .api import visible,link
    rows=[];unread=0
    for item in query.order_by('-id').iterator(chunk_size=100):
        resource=item.resource or {'type':'approval','id':item.instance_id}
        if not visible(request.user,project,resource):continue
        unread+=int(not item.read)
        if len(rows)<100:rows.append({'id':item.pk,'title':item.title,'instance_id':item.instance_id,'read':item.read,'created_at':item.created_at,'link':link(project,resource)})
    return JsonResponse({'rows':rows,'unread':unread})
