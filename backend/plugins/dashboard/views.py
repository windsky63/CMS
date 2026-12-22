import json
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods, require_GET
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from pipecloud.models import Project, BusinessTable, UserProjectRole
from pipecloud.services.rbac import require_permission
from django.core.exceptions import PermissionDenied
from platform_core.form_access import accessible

@require_GET
def dashboard(request,project_id):
    p=Project.objects.filter(pk=project_id).first()
    if not p:return JsonResponse({'error':'应用不存在'},status=404)
    try: require_permission(request.user,p,'dashboard.view')
    except PermissionDenied as e:return JsonResponse({'error':str(e)},status=403)
    tables=accessible(p,request.user).annotate(count=Count('rows',filter=Q(rows__platform_metadata__deleted_at__isnull=True),distinct=True)).order_by('id')
    return JsonResponse({'space':p.project_name,'tables':[{'id':t.pk,'name':t.name,'count':t.count,'fields':len(t.fields)} for t in tables]})
