"""Correct generated display names without replacing customized names or data."""
from copy import deepcopy

from django.db import migrations
from django.db.models import F


def rename_defaults(apps, schema_editor):
    alias = schema_editor.connection.alias
    provisioned = apps.get_model('erp_pipecloud', 'ProvisionedForm')
    tables = apps.get_model('pipecloud', 'BusinessTable').objects.using(alias)
    menus = apps.get_model('pipecloud', 'ApplicationMenu').objects.using(alias)
    audits = apps.get_model('erp_pipecloud', 'MenuProvisioningAudit').objects.using(alias)
    for item in provisioned.objects.using(alias).filter(role='WeldCompletionRecord').select_related('table'):
        if item.table.project_id != item.project_id:
            continue
        old_names = ('WeldCompletionRecord', 'PipeCloud · WeldCompletionRecord')
        if item.table.name in old_names:
            target = 'PipeCloud · 焊口完成记录'
            if not tables.filter(project_id=item.project_id, name=target).exclude(pk=item.table_id).exists():
                tables.filter(pk=item.table_id, name__in=old_names).update(name=target, revision=F('revision') + 1)
        menu = menus.select_for_update().filter(project_id=item.project_id).first()
        if not menu:
            continue
        previous = deepcopy(menu.nodes)
        pending = list(menu.nodes)
        while pending:
            node = pending.pop()
            pending.extend(node.get('children', []))
            if node.get('kind') == 'form' and node.get('table_id') == item.table_id and node.get('name') in old_names:
                node['name'] = '焊口完成记录'
        if menu.nodes != previous:
            revision = menu.revision
            menu.revision += 1
            menu.save(using=alias, update_fields=['nodes', 'revision'])
            audits.create(project_id=item.project_id, previous=previous, current=menu.nodes,
                          previous_revision=revision, revision=menu.revision)


class Migration(migrations.Migration):
    dependencies = [('erp_pipecloud', '0008_stage_file_retention')]
    operations = [migrations.RunPython(rename_defaults, migrations.RunPython.noop, atomic=True)]
