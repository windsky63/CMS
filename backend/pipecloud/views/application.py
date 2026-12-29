import json
import re
from django.core.exceptions import PermissionDenied, ValidationError, ObjectDoesNotExist
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from pipecloud.models import Project, BusinessTable, ApplicationMenu, FormPresentation
from pipecloud.services.rbac import require_permission, permissions_for
from pipecloud.services.business_tables import TableError
from platform_core.form_access import accessible


def validate_menu(nodes, table_ids):
    seen, used = set(), set()
    count = 0

    def visit(items, depth=0):
        nonlocal count
        if not isinstance(items, list) or depth > 8:
            raise ValidationError('菜单最多支持八层分组')
        result = []
        for node in items:
            count += 1
            if count > 300 or not isinstance(node, dict): raise ValidationError('菜单节点过多或格式无效')
            key, name = node.get('id'), node.get('name')
            if not isinstance(key, str) or not key or len(key) > 80 or key in seen: raise ValidationError('菜单标识无效或重复')
            if not isinstance(name, str) or not name.strip() or len(name) > 120: raise ValidationError('菜单名称需为1至120字')
            icon, color = node.get('icon'), node.get('color')
            if icon is not None and icon not in ['folder', 'document', 'users', 'box', 'money', 'cart', 'chart', 'calendar', 'check', 'tools', 'truck', 'building', 'flow', 'clipboard', 'shield', 'settings', 'purchase', 'inventory', 'finance', 'personnel', 'logistics', 'report', 'project', 'organization', 'approval', 'safety', 'schedule', 'maintenance']:
                raise ValidationError('菜单图标无效')
            if color is not None and (not isinstance(color, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', color)):
                raise ValidationError('菜单图标颜色无效')
            seen.add(key)
            item = {'id': key, 'name': name.strip(), 'kind': node.get('kind')}
            if icon is not None: item['icon'] = icon
            if color is not None: item['color'] = color
            if item['kind'] == 'group': item['children'] = visit(node.get('children', []), depth + 1)
            elif item['kind'] == 'dashboard':
                pass
            elif item['kind'] == 'form':
                tid = node.get('table_id')
                if type(tid) is not int or tid not in table_ids or tid in used: raise ValidationError('表单不存在、不属于当前应用或已在菜单中')
                used.add(tid)
                item['table_id'] = tid
            else: raise ValidationError('菜单节点类型无效')
            result.append(item)
        return result

    return visit(nodes)


@require_http_methods(['GET', 'PATCH', 'DELETE'])
def layout(request, project_id):
    if not request.user.is_authenticated or not request.user.is_active: return JsonResponse({'error': '请先登录'}, status=401)
    try:
        project = Project.objects.get(pk=project_id)
        require_permission(request.user, project, 'form.view')
        deleted_table_id = None
        if request.method == 'DELETE':
            from platform_core.role_access import require
            require(request.user, project, 'form.design', whole=True)
            from platform_core.application_menus import remove_node
            from platform_core.context import Context
            body = json.loads(request.body)
            if not isinstance(body, dict): raise ValidationError('请求内容无效')
            deleted_table_id = remove_node(Context(request.user, project), body)
        if request.method == 'PATCH':
            require_permission(request.user, project, 'form.design')
            from platform_core.role_access import require
            require(request.user, project, 'form.design', whole=True)
            body = json.loads(request.body)
            if not isinstance(body, dict): raise ValidationError('请求内容无效')
            with transaction.atomic():
                Project.objects.select_for_update().get(pk=project.pk)
                menu = ApplicationMenu.objects.filter(project=project).first()
                if body.get('revision') != (menu.revision if menu else 0): raise ValidationError('菜单已更新，请刷新后重试')
                nodes = validate_menu(body.get('nodes'), set(accessible(project).values_list('id', flat=True)))
                from platform_core.application_menus import cleanup_removed
                from platform_core.context import Context
                cleanup_removed(Context(request.user, project), menu.nodes if menu else [], nodes)
                if menu:
                    menu.nodes = nodes; menu.revision += 1; menu.save()
                else: ApplicationMenu.objects.create(project=project, nodes=nodes)
        menu = ApplicationMenu.objects.filter(project=project).first()
        presentations = FormPresentation.objects.filter(table__in=accessible(project, request.user))
        from platform_core.role_access import filter_menu, allows
        codes = permissions_for(request.user, project)
        if not allows(request.user, project, 'form.design', whole=True): codes.discard('form.design')
        return JsonResponse({'nodes': filter_menu(request.user, project, menu.nodes if menu else []), 'revision': menu.revision if menu else 0,
            'deleted_table_id': deleted_table_id,
            'permissions': sorted(codes),
            'presentations': list(presentations.values('table_id', 'columns', 'views', 'description', 'title_field', 'revision'))}, json_dumps_params={'ensure_ascii': False})
    except ProtectedError: return JsonResponse({'error': '表单仍有流程、业务绑定或其他受保护资源，不能删除'}, status=400)
    except TableError as exc: return JsonResponse({'error': str(exc)}, status=400)
    except PermissionDenied as exc: return JsonResponse({'error': str(exc)}, status=403)
    except ObjectDoesNotExist: return JsonResponse({'error': '应用不存在'}, status=404)
    except (ValueError, TypeError, ValidationError) as exc:
        return JsonResponse({'error': '；'.join(exc.messages) if isinstance(exc, ValidationError) else '请求无效'}, status=400)
