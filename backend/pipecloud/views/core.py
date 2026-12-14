import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods, require_GET
from django.db.models import Count
from pipecloud.models import Project, BusinessTable, UserProjectRole
from pipecloud.services.rbac import require_permission
from django.core.exceptions import PermissionDenied

def payload(request):
    value = json.loads(request.body or '{}')
    if not isinstance(value, dict): raise ValueError('请求必须是对象')
    return value

def serialize(p): return {'id': p.pk, 'project_name': p.project_name, 'name': p.project_name}

@require_http_methods(['GET','POST'])
def spaces(request):
    if request.method == 'GET':
        rows = Project.objects.all()
        if not request.user.is_superuser: rows=rows.filter(user_roles__user=request.user).distinct()
        return JsonResponse({'rows': [serialize(p) for p in rows]})
    if not request.user.is_superuser: return JsonResponse({'error':'需要管理员权限'},status=403)
    try:
        name=payload(request).get('name','')
        if not isinstance(name,str) or not name.strip() or len(name)>255: raise ValueError('名称须为1至255个字符')
        p=Project.objects.create(project_name=name.strip())
        return JsonResponse(serialize(p),status=201)
    except (ValueError,TypeError) as e: return JsonResponse({'error':str(e)},status=400)

@require_http_methods(['GET','PATCH','DELETE'])
def space(request,project_id):
    p=Project.objects.filter(pk=project_id).first()
    if not p: return JsonResponse({'error':'应用不存在'},status=404)
    if request.method=='GET': return JsonResponse(serialize(p))
    if not request.user.is_superuser: return JsonResponse({'error':'需要管理员权限'},status=403)
    if request.method=='DELETE': p.delete(); return JsonResponse({'deleted':True})
    try:
        name=payload(request).get('name','')
        if not isinstance(name,str) or not name.strip() or len(name)>255: raise ValueError('名称无效')
        p.project_name=name.strip();p.save();return JsonResponse(serialize(p))
    except (ValueError,TypeError) as e: return JsonResponse({'error':str(e)},status=400)

@require_GET
def dashboard(request,project_id):
    p=Project.objects.filter(pk=project_id).first()
    if not p:return JsonResponse({'error':'应用不存在'},status=404)
    try: require_permission(request.user,p,'dashboard.view')
    except PermissionDenied as e:return JsonResponse({'error':str(e)},status=403)
    tables=BusinessTable.objects.filter(project=p).annotate(count=Count('rows')).order_by('id')
    return JsonResponse({'space':p.project_name,'tables':[{'id':t.pk,'name':t.name,'count':t.count,'fields':len(t.fields)} for t in tables]})
