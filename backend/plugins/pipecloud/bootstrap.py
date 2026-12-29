"""Trusted first-enable provisioning. No user impersonation and no business record writes."""
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from pipecloud.models import Project
from platform_core.data_packs import form_order
from .models import FormBinding
from .services import templates, retired_specs, standard_table, check_table, _persist_binding


def initialize(project):
    if connection.in_atomic_block:
        raise ValidationError('标准表单初始化必须在事务外执行')
    from .retirement import retire
    retire(project)
    for binding in FormBinding.objects.filter(workspace__project=project).select_related('table'):
        if binding.role in retired_specs():continue
        if binding.table.project_id != project.pk:
            raise ValidationError(f'{templates()[binding.role]["name"]}存在旧跨项目业务绑定，请先调整为项目内表单；已有数据未复制或覆盖')
    dependencies = {key: spec['relations'].values() for key, spec in templates().items()}
    for role in form_order(dependencies):
        existing = FormBinding.objects.filter(workspace__project=project, role=role).first()
        if existing:
            check_table(project, role, {'table_id': existing.table_id, 'fields': existing.fields})
            continue  # Preserve existing bindings, records and custom fields.
        table = standard_table(project, role)
        binding = {'table_id': table.pk, 'fields': {f['key']: f['key'] for f in templates()[role]['fields']}}
        with transaction.atomic():
            Project.objects.select_for_update().get(pk=project.pk)
            if FormBinding.objects.filter(workspace__project=project, role=role).exists():
                continue
            check_table(project, role, binding)
            _persist_binding(project, None, role, binding, {}, origin='plugin_first_enable')
    from .menus import provision_menu
    provision_menu(project)
    from .dashboard import provision
    provision(project)
