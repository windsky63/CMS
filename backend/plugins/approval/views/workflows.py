import json
from functools import wraps
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.http import JsonResponse
from pipecloud.models import Project, WorkflowDefinition
from plugins.approval.services import workflows as service
from pipecloud.services.rbac import permissions_for, require_permission

def api(methods):
    def decorate(fn):
        @wraps(fn)
        def wrapped(r,*args,**kwargs):
            if r.method not in methods:return JsonResponse({'error':'请求方法不支持'},status=405)
            if not r.user.is_authenticated or not r.user.is_active:return JsonResponse({'error':'请先登录'},status=401)
            try:
                p=Project.objects.get(pk=int(r.GET.get('project_id','')))
                if not permissions_for(r.user,p):raise PermissionDenied('没有应用访问权限')
                b=json.loads(r.body) if r.body else {}
                if not isinstance(b,dict):raise ValidationError('请求无效')
                return JsonResponse(fn(r,p,b,*args,**kwargs))
            except PermissionDenied as e:return JsonResponse({'error':str(e)},status=403)
            except ObjectDoesNotExist:return JsonResponse({'error':'流程或记录不存在'},status=404)
            except (ValidationError,ValueError,TypeError) as e:return JsonResponse({'error':'；'.join(e.messages) if isinstance(e,ValidationError) else '请求无效'},status=400)
        return wrapped
    return decorate

@api({'GET','POST'})
def definitions(r,p,b):
    require_permission(r.user,p,'form.view')
    if r.method=='POST':service.publish(p,r.user,b)
    from platform_core.models import Department
    from platform_core.form_access import accessible
    return dict(definitions=list(WorkflowDefinition.objects.filter(table__in=accessible(p,r.user),table__project=p).values('id','table_id','name','nodes','version','enabled')),members=list(service.members(p).values('id','username')),departments=list(Department.objects.filter(project=p).values('code','name')),permissions=sorted(permissions_for(r.user,p)))

@api({'GET','POST'})
def instances(r,p,b):
    if r.method=='POST':return {'instance':service.payload(service.start(p,r.user,b),r.user,True)}
    q=service.visible(p,r.user);u=r.user
    filters=dict(todo=dict(tasks__user=u,tasks__kind='approval',tasks__status='pending',status='running'),read=dict(tasks__user=u,tasks__kind='cc',tasks__status='pending'),started=dict(starter=u),done=dict(tasks__user=u,tasks__status__in=['approved','rejected','read']))
    counts={k:q.filter(**filters[k]).distinct().count() for k in ('todo','read','started')};box=r.GET.get('box','todo')
    if box in filters:q=q.filter(**filters[box])
    elif box!='all' or 'workflow.manage' not in permissions_for(u,p):raise PermissionDenied('无权查看此列表')
    return dict(instances=[service.payload(i,u) for i in q.distinct().select_related('starter').order_by('-id')[:100]],counts=counts)

@api({'GET','POST'})
def detail(r,p,b,instance_id):
    i=service.act(p,r.user,instance_id,b) if r.method=='POST' else service.visible(p,r.user).get(pk=instance_id)
    return {'instance':service.payload(i,r.user,True)}
