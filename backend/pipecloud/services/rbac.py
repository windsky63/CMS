from django.core.exceptions import PermissionDenied
from pipecloud.models import UserProjectRole

PERMISSIONS = {
    'project.view': ('项目', '查看项目'), 'project.edit': ('项目', '编辑项目资料'),
    
    'form.view': ('自建表', '查看表及记录'), 'form.design': ('自建表', '设计表结构与关联'),
    'form.delete': ('自建表', '删除表'), 'form.record.create': ('自建表', '新增记录'),
    'form.record.edit': ('自建表', '修改记录'), 'form.record.delete': ('自建表', '删除记录'),
    'form.ai': ('自建表', 'AI辅助建表'),
    'dashboard.view': ('看板', '查看看板'), 'dashboard.edit': ('看板', '编辑图表与布局'),
    'dashboard.pages': ('看板', '管理看板页面'), 'dashboard.restore': ('看板', '恢复看板版本'),
    'assistant.use': ('助手', '使用AI助手'),
}


def permissions_for(user, project):
    if not user or not user.is_authenticated or not user.is_active: return set()
    if user.is_superuser: return set(PERMISSIONS)
    result = set()
    for codes in UserProjectRole.objects.filter(user=user, project=project).values_list('role__permissions', flat=True):
        result.update(code for code in codes if code in PERMISSIONS)
    return result


def require_permission(user, project, code):
    if code not in permissions_for(user, project): raise PermissionDenied(f'没有“{PERMISSIONS.get(code, ("", code))[1]}”权限')


def form_permission(action, method):
    if method == 'GET': return 'form.view'
    if action == 'apply_proposal': return 'form.ai'
    if action in ('tables', 'table_detail'): return 'form.delete' if method == 'DELETE' else 'form.design'
    return {'POST':'form.record.create', 'PATCH':'form.record.edit', 'DELETE':'form.record.delete'}.get(method, 'form.view')


def endpoint_permission(suffix, action, method):
    if suffix.startswith('business-tables/'): return form_permission(action, method)
    if 'data-dashboard/' in suffix: return 'dashboard.view' if method in ('GET','HEAD','OPTIONS') else 'dashboard.edit'
    return 'project.view' if method in ('GET','HEAD','OPTIONS') else 'project.edit'
