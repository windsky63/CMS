"""Menu mutations share the project's lock and plugin-owned cleanup hooks."""
from copy import deepcopy
import re
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.module_loading import import_string
from pipecloud.models import ApplicationMenu, BusinessTable, Project
from pipecloud.services.rbac import require_permission
from .registry import menu_node_handler


def flatten(nodes):
    for node in nodes:
        yield node
        yield from flatten(node.get('children', []))


def cleanup_removed(ctx, previous, current):
    before = {(node['id'], node['kind']): node for node in flatten(previous)}
    after = {(node['id'], node['kind']): node for node in flatten(current)}
    handlers = []
    for key in before.keys() ^ after.keys():
        node = before.get(key) or after[key]
        if node['kind'] in {'form','group'}:
            continue
        handler = menu_node_handler(node['kind'])
        if not handler:
            raise ValidationError('对应菜单插件未启用，无法修改此节点')
        handlers.append((handler, node, key in before))
    from .role_access import permission_read
    with permission_read():
        for code in sorted({handler['permission'] for handler, _, _ in handlers}):
            require_permission(ctx.user, ctx.project, code)
    for handler, node, removed in handlers:
        if removed:
            import_string(handler['delete'])(ctx, node)


def locate(nodes, node_id):
    for node in nodes:
        if node['id'] == node_id:
            return nodes, node
        found = locate(node.get('children', []), node_id)
        if found:
            return found
    return None


@transaction.atomic
def remove_node(ctx, body):
    require_permission(ctx.user, ctx.project, 'form.design')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    menu = ApplicationMenu.objects.filter(project=ctx.project).first()
    if body.get('revision') != (menu.revision if menu else 0):
        raise ValidationError('菜单已更新，请刷新后重试')
    previous = menu.nodes if menu else []
    nodes = deepcopy(previous)
    found = locate(nodes, body.get('node_id'))
    if not found and isinstance(body.get('node_id'), str):
        implicit = re.fullmatch(r'form-([1-9][0-9]*)', body['node_id'])
        if implicit:
            table = BusinessTable.objects.filter(pk=implicit[1], project=ctx.project).first()
            if table and not any(node.get('table_id') == table.pk for node in flatten(nodes)):
                node = {'id':body['node_id'], 'kind':'form', 'table_id':table.pk, 'name':table.name}
                nodes.append(node)
                found = nodes, node
    if not found:
        raise ValidationError('菜单节点不存在，请刷新')
    siblings, node = found
    deleted_table_id = None
    if node['kind'] == 'group' and node.get('children'):
        raise ValidationError('请先将分组内的表单、看板和子分组移出')
    if node['kind'] == 'form':
        from pipecloud.services.business_tables import delete_definition
        require_permission(ctx.user, ctx.project, 'form.delete')
        delete_definition(ctx.project, node['table_id'], body.get('table_revision'))
        deleted_table_id = node['table_id']
    siblings.remove(node)
    cleanup_removed(ctx, previous, nodes)
    if menu:
        menu.nodes = nodes
        menu.revision += 1
        menu.save(update_fields=['nodes','revision'])
    else:
        ApplicationMenu.objects.create(project=ctx.project, nodes=nodes)
    return deleted_table_id
