from django.db import migrations


def initialize(apps, schema_editor):
    Policy = apps.get_model('erp_platform', 'RegistrationPolicy')
    if Policy.objects.filter(pk=1).exists(): return
    Role = apps.get_model('pipecloud', 'AccessRole')
    name, number = '普通用户', 1
    while Role.objects.filter(name=name).exists():
        number += 1
        name = f'普通用户（注册默认 {number}）'
    role = Role.objects.create(name=name, permissions=['project.view', 'form.view'])
    apps.get_model('erp_platform', 'RoleScopePolicy').objects.create(role=role)
    Policy.objects.create(pk=1, default_role=role)


class Migration(migrations.Migration):
    dependencies = [('erp_platform', '0026_deletion_default_plugin_tombstone')]
    operations = [migrations.RunPython(initialize, migrations.RunPython.noop)]
