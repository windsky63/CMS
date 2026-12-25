"""Upgrade unchanged defaults; preserve explicitly customized permissions and scopes."""
from django.db import migrations

LEGACY_PERMISSIONS = ['project.view', 'project.edit', 'form.view', 'form.record.create', 'form.record.edit', 'workflow.design', 'workflow.start', 'workflow.manage', 'dashboard.view', 'dashboard.edit', 'dashboard.pages', 'dashboard.restore', 'assistant.use', 'pcf_idf.view', 'pcf_idf.run', 'pipecloud.view', 'pipecloud.run', 'prefab_depth.view', 'prefab_depth.run', 'directory.manage', 'applications.manage']
DESIGN_PERMISSIONS = ['form.design', 'form.ai', 'pipecloud.configure']


def upgrade_default_permissions(apps, schema_editor):
    Preset = apps.get_model('erp_platform', 'PresetRole')
    Role = apps.get_model('pipecloud', 'AccessRole')
    alias = schema_editor.connection.alias
    marker = Preset.objects.using(alias).filter(key='administrator').first()
    if not marker:
        return
    role = Role.objects.using(alias).get(pk=marker.role_id)
    if set(role.permissions) == set(LEGACY_PERMISSIONS):
        role.permissions = [*role.permissions, *DESIGN_PERMISSIONS]
        role.save(using=alias, update_fields=['permissions'])


class Migration(migrations.Migration):
    dependencies = [('erp_platform', '0031_resumable_file_uploads')]
    operations = [migrations.RunPython(upgrade_default_permissions, migrations.RunPython.noop)]
