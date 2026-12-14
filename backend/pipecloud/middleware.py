import json
import re


class ProjectAccessMiddleware:
    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request): return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        from django.conf import settings
        from django.http import JsonResponse
        from pipecloud.models import Project
        from pipecloud.services.dashboard_access import dashboard_permissions
        path = request.path
        if not path.startswith('/api/pipecloud/'): return None
        suffix = path[len('/api/pipecloud/'):]
        if suffix in ('assistant/csrf/', 'assistant/dashboard-session/', 'assistant/status/'): return None
        if not request.user.is_authenticated or not request.user.is_active: return JsonResponse({'error': '请先登录'}, status=401)
        if suffix.startswith(('assistant/', 'accounts/')): return None
        if request.user.is_superuser: return None
        if suffix == 'projects/' and request.method == 'GET': return None
        pid = kwargs.get('project_id') or request.GET.get('project_id') or request.POST.get('project_id')
        if not pid and request.content_type == 'application/json':
            try: pid = json.loads(request.body).get('project_id')
            except (ValueError, AttributeError): pass
        if not pid: return JsonResponse({'error': '此操作需要系统管理员权限或明确的项目范围'}, status=403)
        try: project = Project.objects.get(pk=int(pid))
        except (ValueError, TypeError, Project.DoesNotExist): return JsonResponse({'error': '项目不存在'}, status=404)
        from pipecloud.services.rbac import permissions_for, endpoint_permission
        required = endpoint_permission(suffix, getattr(view,'__name__',''), request.method)
        if suffix.endswith('data-dashboard/save/') and {'dashboard.edit','dashboard.pages'} & permissions_for(request.user,project): return None
        if required not in permissions_for(request.user, project): return JsonResponse({'error': '没有执行当前行为的权限', 'permission':required}, status=403)
        if suffix.rstrip('/') == f'projects/{pid}' and request.method == 'DELETE': return JsonResponse({'error': '删除项目需要管理员权限'}, status=403)
        return None

WRITE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}
SENSITIVE_KEYS = {'password', 'oldPassword', 'newPassword', 'token', 'stageToken', 'secret', 'authorization'}
ACTION_NAMES = {
    'run': '执行排产操作',
    'save': '保存数据',
    'upload': '上传文件',
    'import': '导入数据',
    'export': '导出数据',
    'delete': '删除数据',
    'clear': '清空数据',
    'cancel': '取消任务',
    'commit': '确认保存计划',
    'move': '调整计划日期',
    'release': '释放材料锁定',
}


def _clean_detail(value):
    if isinstance(value, dict):
        return {
            key: ('***' if key.lower() in {item.lower() for item in SENSITIVE_KEYS} else _clean_detail(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_clean_detail(item) for item in value[:100]]
    return value


def _action_name(path):
    parts = [part for part in path.strip('/').split('/') if part]
    marker = next((part for part in reversed(parts) if part in ACTION_NAMES), '')
    if '/run/' in path and parts:
        return f'{ACTION_NAMES["run"]}：{parts[-1]}'
    return ACTION_NAMES.get(marker, f'{"/".join(parts[-2:]) or path}')


class OperationLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Assistant tools may save dashboard presentation settings, but never
        # business records. Do not log private chat text or invalidate business caches.
        if request.path.startswith('/api/pipecloud/assistant/'):
            return response
        # Dashboard reads use POST for structured filters. Mutations have their
        # own audit entries; none of these routes changes business source rows.
        if '/data-dashboard/' in request.path:
            return response
        if request.method not in WRITE_METHODS or not request.path.startswith('/api/pipecloud/'):
            return response
        project_id = request.GET.get('project_id') or request.GET.get('projectId') or request.POST.get('project_id')
        if response.status_code < 400:
            try:
                from pipecloud.services.dashboard_cache import invalidate_dashboard_cache

                invalidate_dashboard_cache(project_id)
            except Exception:
                # Cache invalidation must never turn a successful write into an error.
                pass
        try:
            from pipecloud.models import OperationLog, Project

            detail = {}
            content_type = request.headers.get('Content-Type', '')
            if 'application/json' in content_type and request.body:
                detail = _clean_detail(json.loads(request.body.decode('utf-8')))
            elif request.FILES:
                detail = {'files': [file.name for file in request.FILES.values()]}
            project = Project.objects.filter(pk=project_id).only('project_name').first() if project_id else None
            user = getattr(request, 'user', None)
            user_name = user.get_username() if user and user.is_authenticated else request.headers.get('X-User-Name', '匿名用户')
            forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
            ip_address = (forwarded.split(',')[0].strip() if forwarded else request.META.get('REMOTE_ADDR')) or None
            OperationLog.objects.create(
                user_name=user_name or '匿名用户',
                action=_action_name(request.path),
                method=request.method,
                path=request.path,
                project_id_value=project.pk if project else (int(project_id) if str(project_id or '').isdigit() else None),
                project_name=project.project_name if project else '',
                status_code=response.status_code,
                succeeded=response.status_code < 400,
                detail=detail,
                ip_address=ip_address,
                user_agent=request.headers.get('User-Agent', '')[:2000],
            )
        except Exception:
            # Logging must never break the business operation, including before migrations run.
            pass
        return response
