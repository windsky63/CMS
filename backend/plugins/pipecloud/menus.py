"""Additive form menu provisioning from stable business roles."""
from copy import deepcopy
import json
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from pipecloud.models import ApplicationMenu, Project
from platform_core.application_menus import flatten, locate
from .models import FormBinding, MenuProvisioningAudit
from .services import templates


def menu_groups():
    data = json.loads((Path(settings.BASE_DIR) / 'initial_data/pipecloud/v4/menu.json').read_text(encoding='utf-8'))
    groups = data['groups']
    roles = [role for group in groups for role in group['roles']]
    if data['version'] != 4 or len(roles) != len(set(roles)) or set(roles) != set(templates()):
        raise ValidationError('PipeCloud 菜单配置与业务角色不一致')
    if len({group['id'] for group in groups}) != len(groups):
        raise ValidationError('PipeCloud 菜单分组标识重复')
    return groups


@transaction.atomic
def provision_menu(project):
    Project.objects.select_for_update().get(pk=project.pk)
    bindings = {item.role: item for item in FormBinding.objects.filter(workspace__project=project,role__in=templates()).select_related('table')}
    groups = menu_groups()
    if set(bindings) != set(templates()) or any(item.table.project_id != project.pk for item in bindings.values()):
        raise ValidationError('业务表单绑定不完整或不属于当前应用，无法编排菜单')
    menu = ApplicationMenu.objects.filter(project=project).first()
    previous = deepcopy(menu.nodes) if menu else []
    nodes = deepcopy(previous)
    found = locate(nodes, 'pipecloud')
    if found:
        root = found[1]
        if root['kind'] != 'group':
            raise ValidationError('PipeCloud 菜单标识已被其他节点使用，请先调整该节点')
    else:
        root = {'id': 'pipecloud', 'kind': 'group', 'name': 'PipeCloud', 'icon': 'tools', 'children': []}
        nodes.append(root)
    bound_ids = {item.table_id for item in bindings.values()}
    relocating = {node['table_id']: node for node in nodes if node['kind'] == 'form' and node['table_id'] in bound_ids}
    nodes = [node for node in nodes if node['kind'] != 'form' or node['table_id'] not in bound_ids]
    used = {node['table_id'] for node in flatten(nodes) if node['kind'] == 'form'}
    added = moved = 0
    for group in groups:
        key = f'pipecloud.group.{group["id"]}'
        found = locate(nodes, key)
        if found:
            target = found[1]
            if target['kind'] != 'group':
                raise ValidationError('PipeCloud 功能分组标识已被其他节点使用')
        else:
            target = {'id': key, 'kind': 'group', 'name': group['name'], 'icon': 'folder', 'children': []}
            root.setdefault('children', []).append(target)
        for role in group['roles']:
            binding = bindings[role]
            if binding.table_id in used:
                continue  # Preserve any existing manually nested placement.
            node = relocating.get(binding.table_id)
            if node:
                moved += 1
            else:
                node = {'id': f'pipecloud.form.{role}', 'kind': 'form', 'name': templates()[role]['name'],
                        'table_id': binding.table_id, 'icon': 'document'}
                added += 1
            target.setdefault('children', []).append(node)
            used.add(binding.table_id)
    if nodes == previous:
        return {'revision': menu.revision, 'added': 0, 'moved': 0}
    from pipecloud.views.application import validate_menu
    from platform_core.form_access import accessible
    validate_menu(nodes, set(accessible(project).values_list('pk', flat=True)))
    before_revision = menu.revision if menu else 0
    if menu:
        menu.nodes = nodes
        menu.revision += 1
        menu.save(update_fields=['nodes', 'revision'])
    else:
        menu = ApplicationMenu.objects.create(project=project, nodes=nodes)
    MenuProvisioningAudit.objects.create(project=project, previous=previous, current=nodes,
                                        previous_revision=before_revision, revision=menu.revision)
    return {'revision': menu.revision, 'added': added, 'moved': moved}
