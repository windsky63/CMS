"""PipeCloud business roles backed exclusively by CMS forms, never legacy ORM tables."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from pipecloud.models import BusinessTable, Project
from pipecloud.services import business_tables as forms
from pipecloud.services.rbac import require_permission
from .models import Workspace, FormBinding, BindingAudit, ProvisionedForm
from platform_core.applications import require_application
from platform_core.data_access import scoped_rows
from platform_core.form_access import resolve, resolve_private
from platform_core.record_context import mutation


NATIVE_TYPES = {'pipecloud.json': 'json', 'pipecloud.datetime': 'datetime',
                'pipecloud.integer': 'integer', 'pipecloud.positive_integer': 'integer'}


@lru_cache(maxsize=1)
def templates():
    source = Path(settings.BASE_DIR) / 'initial_data/pipecloud/v1/catalog.json'
    roles = json.loads(source.read_text(encoding='utf-8'))['roles']
    supplement = Path(settings.BASE_DIR) / 'initial_data/pipecloud/v2/inventory.json'
    roles += json.loads(supplement.read_text(encoding='utf-8'))['roles']
    # Source catalogs describe the historical storage. Only newly provisioned fields use native types.
    for role in roles:
        for field in role['fields']:
            if field.get('control') in NATIVE_TYPES:
                control = field.pop('control')
                role['metadata'][field['key']]['legacy_control'] = control
                field['type'] = NATIVE_TYPES[control]
    corrections = json.loads((Path(settings.BASE_DIR) / 'initial_data/pipecloud/v3/field_types.json').read_text(encoding='utf-8'))
    for role in roles:
        for field in role['fields']:
            correction = corrections['fields'].get(role['id'], {}).get(field['key'])
            if correction:
                field['type'] = correction['type']
                role['metadata'][field['key']]['default'] = correction['default']
    return {role['id']: role for role in roles}


def role_spec(role):
    if role not in templates():
        raise ValidationError('未知的 PipeCloud 业务表单角色')
    return templates()[role]


def validate_config(values):
    if set(values) != {'bindings'} or not isinstance(values['bindings'], dict):
        raise ValidationError('配置仅接受 bindings 对象')
    for role, binding in values['bindings'].items():
        spec = role_spec(role)
        if not isinstance(binding, dict) or set(binding) != {'table_id', 'fields'}:
            raise ValidationError('表单绑定格式无效')
        if type(binding['table_id']) is not int or binding['table_id'] <= 0:
            raise ValidationError('表单标识无效')
        mapping = binding['fields']
        if not isinstance(mapping, dict) or set(mapping) != {f['key'] for f in spec['fields']}:
            raise ValidationError(f'{spec["name"]}的字段映射不完整')
        if any(not isinstance(key, str) for key in mapping.values()) or len(set(mapping.values())) != len(mapping):
            raise ValidationError('字段映射必须一一对应')
    ids = [item['table_id'] for item in values['bindings'].values()]
    if len(ids) != len(set(ids)):
        raise ValidationError('不同业务角色必须绑定独立表单')
    return values


def check_table(project, role, binding):
    table = resolve_private(project, binding['table_id'])
    if table.schema_busy:
        raise ValidationError('绑定表单结构正在更新')
    fields = {f['key']: f for f in table.fields}
    spec = role_spec(role)
    for field in spec['fields']:
        target = fields.get(binding['fields'].get(field['key']))
        legacy = spec['metadata'].get(field['key'], {}).get('legacy_control')
        if not target or (target['type'] != field['type'] and not (legacy and target.get('control') == legacy)):
            raise ValidationError(f'{field["label"]}的字段缺失或类型不匹配')
        if field['required'] and not target['required'] or field['unique'] and not target['unique']:
            raise ValidationError(f'{field["label"]}的必填或唯一约束不匹配')
    for key, target_role in role_spec(role)['relations'].items():
        target_binding = FormBinding.objects.filter(workspace__project=project, role=target_role).first()
        if not target_binding:
            raise ValidationError(f'请先绑定关联表单：{role_spec(target_role)["name"]}')
        expected = {'table': f'custom:{target_binding.table_id}', 'field': target_binding.fields['record_key']}
        if fields[binding['fields'][key]].get('reference') != expected:
            raise ValidationError(f'{key}须在 CMS 表单设计中关联到{role_spec(target_role)["name"]}的记录标识')
    return table


def config(project, actor):
    require_application(project, actor, 'pipecloud')
    workspace = Workspace.objects.filter(project=project).first()
    bindings = {b.role: {'table_id': b.table_id, 'fields': b.fields} for b in workspace.bindings.all()} if workspace else {}
    return {'revision': workspace.revision if workspace else 0, 'values': {'bindings': bindings}}


@transaction.atomic
def bind(project, actor, role, body):
    require_permission(actor, project, 'pipecloud.configure')
    require_permission(actor, project, 'form.design')
    require_permission(actor, project, 'project.edit')
    from platform_core.role_access import require
    table = resolve(project, body.get('table_id'))
    require(actor, project, 'form.design', table)
    require(actor, project, 'pipecloud.configure', table)
    Project.objects.select_for_update().get(pk=project.pk)
    state = config(project, actor)
    if body.get('revision') != state['revision']:
        raise ValidationError('配置已更新，请刷新后重试')
    binding = {'table_id': body.get('table_id'), 'fields': body.get('fields')}
    values = deepcopy(state['values'])
    values['bindings'][role] = binding
    validate_config(values)
    table = check_table(project, role, binding)
    old = state['values']['bindings'].get(role)
    if old and old != binding:
        old_table = check_table(project, role, old)
        require(actor, project, 'form.design', old_table)
        require(actor, project, 'pipecloud.configure', old_table)
        if old_table.rows.exists():
            raise ValidationError('原绑定表单已有业务数据，须先完成显式数据迁移，不能直接改绑')
        for other in BusinessTable.objects.filter(project=project).exclude(pk=old_table.pk):
            if any((field.get('reference') or {}).get('table') == f'custom:{old_table.pk}' for field in other.fields):
                raise ValidationError('原绑定表单仍被其他表单关联，须先完成关联迁移，不能直接改绑')
    _persist_binding(project, actor, role, binding, old or {})
    return table


def _persist_binding(project, actor, role, binding, previous, origin=None):
    """Internal metadata write; callers hold the project lock and validate the binding."""
    workspace, _ = Workspace.objects.get_or_create(project=project)
    table = BusinessTable.objects.get(pk=binding['table_id'])
    FormBinding.objects.update_or_create(workspace=workspace, role=role, defaults={'table': table, 'fields': binding['fields']})
    workspace.revision += 1
    workspace.save(update_fields=['revision'])
    audit = dict(binding, origin=origin) if origin else binding
    BindingAudit.objects.create(workspace=workspace, actor=actor, role=role, previous=previous, current=audit)


def create_form(project, actor, role, body):
    """DDL uses the platform service outside atomic transactions; never overwrite existing forms."""
    require_permission(actor, project, 'pipecloud.configure')
    require_permission(actor, project, 'form.design')
    require_permission(actor, project, 'project.edit')
    from platform_core.role_access import require
    require(actor, project, 'form.design', whole=True)
    spec = role_spec(role)
    state = config(project, actor)
    if body.get('revision') != state['revision']:
        raise ValidationError('配置已更新，请刷新后重试')
    if role in state['values']['bindings']:
        return check_table(project, role, state['values']['bindings'][role])
    table = standard_table(project, role)
    bind(project, actor, role, {'revision': state['revision'], 'table_id': table.pk,
                              'fields': {f['key']: f['key'] for f in spec['fields']}})
    return table


def standard_table(project, role):
    """Shared creation path for permission-checked user actions and trusted initialization."""
    spec = role_spec(role)
    name = f'PipeCloud · {spec["name"]}'
    provisioned = ProvisionedForm.objects.filter(project=project, role=role).select_related('table').first()
    if provisioned:
        table = provisioned.table
        if table.project_id != project.pk:
            raise ValidationError('标准表单来源不属于当前应用')
    elif BusinessTable.objects.filter(project=project, name=name).exists():
        raise ValidationError(f'已存在同名表单“{name}”，请先在业务表单绑定中明确选择该表单，或调整其名称；不会自动接管人工表单')
    else:
        fields = deepcopy(spec['fields'])
        for key, target_role in spec['relations'].items():
            target_binding = FormBinding.objects.filter(workspace__project=project, role=target_role).first()
            if not target_binding:
                raise ValidationError(f'请先创建或绑定{role_spec(target_role)["name"]}')
            field = next(f for f in fields if f['key'] == key)
            field['reference'] = {'table': f'custom:{target_binding.table_id}', 'field': target_binding.fields['record_key']}
        table = forms.save_definition(project, {'name': name, 'fields': fields})
        ProvisionedForm.objects.create(project=project, role=role, table=table)
    return table


class Repository:
    def __init__(self, project, actor, role):
        self.project, self.actor, self.role = project, actor, role
        state = config(project, actor)
        self.binding = state['values']['bindings'].get(role)
        if not self.binding:
            raise ValidationError(f'请先绑定{role_spec(role)["name"]}表单')
        self.table = check_table(project, role, self.binding)
        self.json_text = {f['key'] for f in self.table.fields if f.get('control') == 'pipecloud.json'}

    def matching(self, filters=None):
        rows = scoped_rows(self.project, self.actor, self.table)
        for name,value in (filters or {}).items():
            key,_,lookup = name.partition('__')
            if key not in self.binding['fields'] or lookup not in ('','in'):
                raise ValidationError('业务筛选字段或操作无效')
            rows = rows.filter(**{f"values__{self.binding['fields'][key]}" + (f'__{lookup}' if lookup else ''):value})
        return rows

    def rows(self, offset=0, limit=100, *, filters=None):
        rows = self.matching(filters).order_by('pk')[offset:offset + limit]
        return [{'id': row.pk, 'revision': row.revision, 'values': self.values(row)} for row in rows]

    def values(self, row):
        values = {}
        for key, target in self.binding['fields'].items():
            value = row.values.get(target)
            if target in self.json_text and value is not None:
                value = json.loads(value)
            values[key] = value
        return values

    def save(self, values, *, row_id=None, revision=None, schema_revision=None, source='pipecloud'):
        resolve(self.project, self.table.pk, write=True)
        require_permission(self.actor, self.project, 'form.record.edit' if row_id else 'form.record.create')
        from platform_core.role_access import require
        require(self.actor, self.project, 'form.record.edit' if row_id else 'form.record.create', self.table)
        if not isinstance(values, dict) or set(values) - self.binding['fields'].keys():
            raise ValidationError('业务记录字段无效')
        # Client schema revisions are mandatory: stale forms must not silently write a new structure.
        if schema_revision != self.table.revision:
            raise ValidationError('表结构已更新，请刷新后重试')
        record = None
        if row_id:
            record = self.table.rows.filter(pk=row_id).first()
            if not record:
                raise ValidationError('记录不存在或不属于绑定表单')
        raw = deepcopy(record.values) if record else {self.binding['fields'][key]: meta['default'] for key, meta in role_spec(self.role)['metadata'].items() if meta.get('default') is not None}
        for key, value in values.items():
            meta = role_spec(self.role)['metadata'].get(key, {})
            if meta.get('max_length') and value is not None and len(str(value)) > meta['max_length']:
                raise ValidationError(f'{key}超过允许长度')
            raw[self.binding['fields'][key]] = value
        for target in self.json_text:
            if raw.get(target) is not None and not isinstance(raw[target], str):
                raw[target] = json.dumps(raw[target], ensure_ascii=False, allow_nan=False)
        identity = self.binding['fields']['record_key']
        if record and raw.get(identity) != record.values.get(identity):
            raise ValidationError('已有记录的标识不能修改')
        if not record and not raw.get(identity):
            raw[identity] = uuid4().hex
        with mutation(self.actor,self.project,source=source):
            return forms.save_row(self.project, self.table.pk,
                                  {'schemaRevision': schema_revision, 'revision': revision, 'values': raw}, row_id)


@transaction.atomic
def save_records(project, actor, role, body):
    require_permission(actor, project, 'pipecloud.run')
    # Serialize config changes with the whole business write, including foreign-key lookups.
    Project.objects.select_for_update().get(pk=project.pk)
    repo = Repository(project, actor, role)
    records = body.get('records')
    if not isinstance(records, list) or not 1 <= len(records) <= 500:
        raise ValidationError('每批接受 1 至 500 条记录')
    result = []
    for item in records:
        if not isinstance(item, dict):
            raise ValidationError('记录格式无效')
        values = item.get('values')
        if not isinstance(values, dict):
            raise ValidationError('记录字段无效')
        row = repo.save(values, row_id=item.get('id'), revision=item.get('revision'), schema_revision=body.get('schemaRevision'), source='pipecloud.records')
        result.append(forms.record_payload(row))
    return result


def process_sequence(ctx):
    repo = Repository(ctx.project, ctx.user, 'ProjectConstraint')
    key = repo.binding['fields']['rule_key']
    rows = scoped_rows(ctx.project, ctx.user, repo.table)
    row = rows.filter(**{f'values__{key}': 'coating_welding_sequence'}).first()
    if not row:
        return {'sequence': 'coating_before_welding', 'revision': 0}
    values = repo.values(row)
    parameters = values.get('parameters')
    if not isinstance(parameters, dict):
        raise ValidationError('工序顺序参数须为 JSON 对象')
    return {'sequence': parameters.get('sequence') if values.get('enabled') else 'coating_before_welding',
            'revision': row.revision, 'id': row.pk}


@transaction.atomic
def save_sequence(ctx, body):
    require_permission(ctx.user, ctx.project, 'pipecloud.configure')
    require_permission(ctx.user, ctx.project, 'project.edit')
    if not isinstance(body, dict) or body.get('sequence') not in (
            'coating_before_welding', 'welding_before_coating', 'no_fixed_order'):
        raise ValidationError('工序顺序无效')
    Project.objects.select_for_update().get(pk=ctx.project.pk)
    current = process_sequence(ctx)
    if current['revision'] != body.get('revision'):
        raise ValidationError('工序顺序已更新，请刷新后重试')
    repo = Repository(ctx.project, ctx.user, 'ProjectConstraint')
    repo.save({'rule_key': 'coating_welding_sequence', 'enabled': True, 'parameters': {'sequence': body['sequence']}},
              row_id=current.get('id'), revision=current['revision'], schema_revision=repo.table.revision)
