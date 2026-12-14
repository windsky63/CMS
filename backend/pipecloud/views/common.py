from pathlib import Path
from django.conf import settings
from pipecloud.models import Project

def _request_project_context(request, required=False):
    pid = request.GET.get('project_id') or request.POST.get('project_id')
    root = settings.BASE_DIR / 'file'
    if not pid: return None, root, '请先选择应用' if required else ''
    try: project = Project.objects.get(pk=int(pid))
    except (ValueError, TypeError, Project.DoesNotExist): return None, root, '应用不存在'
    return project, root / str(project.pk), ''
