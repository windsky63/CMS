"""Replay portable business-table definitions without overwriting local data."""
from copy import deepcopy

from pipecloud.models import BusinessTable, BusinessTableKey, Project
from . import business_tables as tables


def build_plan(config, project_name=None):
    if not isinstance(config, dict) or config.get('format_version') != 1:
        raise ValueError('配置 format_version 必须为 1')
    name = project_name if project_name is not None else config.get('project')
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 255:
        raise ValueError('必须提供有效的业务空间名称 project')
    name = name.strip()
    matches = list(Project.objects.filter(project_name=name)[:2])
    if len(matches) > 1:
        raise ValueError('业务空间名称不唯一，请先处理重名空间')
    project = matches[0] if matches else None
    definitions = config.get('tables', [])
    if not isinstance(definitions, list):
        raise ValueError('tables 必须为数组')
    specs = {}
    for raw in definitions:
        if not isinstance(raw, dict):
            raise ValueError('表定义必须为对象')
        spec = deepcopy(raw)
        table_name = spec.get('name')
        if not isinstance(table_name, str) or not table_name.strip() or len(table_name) > 120:
            raise ValueError('表名必须为 1 至 120 个字符')
        spec['name'] = table_name = table_name.strip()
        if table_name in specs:
            raise ValueError(f'重复表名：{table_name}')
        fields = spec.get('fields')
        if not isinstance(fields, list) or any(not isinstance(f, dict) for f in fields):
            raise ValueError(f'{table_name} 的 fields 必须为字段对象数组')
        # Validate ordinary fields before resolving portable references.
        normalized = tables.validate_fields(None, [
            {k: v for k, v in field.items() if k != 'reference'} for field in fields
        ])
        for field, original in zip(normalized, fields):
            if 'reference' in original:
                ref = original['reference']
                if (not isinstance(ref, dict) or not isinstance(ref.get('table'), str)
                        or not isinstance(ref.get('field'), str)):
                    raise ValueError(f'{table_name} 的关联配置无效')
                field['reference'] = {'table': ref['table'], 'field': ref['field']}
        spec['fields'] = normalized
        rows = spec.get('rows', [])
        if not isinstance(rows, list):
            raise ValueError(f'{table_name} 的 rows 必须为数组')
        spec['rows'] = rows
        seed_key = spec.get('seed_key')
        if rows and not any(f['key'] == seed_key and f['unique'] and f['required'] for f in normalized):
            raise ValueError(f'{table_name} 的 seed_key 必须指向必填唯一字段')
        keys = set()
        for i, row in enumerate(rows):
            if not isinstance(row, dict) or set(row) - {f['key'] for f in normalized}:
                raise ValueError(f'{table_name} 的第 {i + 1} 行字段无效')
            values = {f['key']: tables.normalize(f, row.get(f['key'])) for f in normalized}
            key = tables.key_value(values[seed_key])
            if key in keys:
                raise ValueError(f'{table_name} 的基础数据标识重复：{key}')
            keys.add(key)
            rows[i] = values
        specs[table_name] = spec

    ordered, visiting, visited = [], set(), set()

    def visit(table_name):
        if table_name in visiting:
            raise ValueError('表关联存在循环依赖，初始化配置只支持无环关联')
        if table_name in visited:
            return
        visiting.add(table_name)
        spec = specs[table_name]
        for field in spec['fields']:
            ref = field.get('reference')
            if not ref:
                continue
            target = specs.get(ref['table'])
            if target is None:
                raise ValueError(f'关联目标 {ref["table"]} 必须包含在同一配置中')
            target_field = next((f for f in target['fields'] if f['key'] == ref['field']), None)
            if not target_field or not target_field['unique'] or target_field['type'] != field['type']:
                raise ValueError(f'{table_name}.{field["key"]} 必须关联同类型的唯一字段')
            visit(ref['table'])
        visiting.remove(table_name)
        visited.add(table_name)
        ordered.append(spec)

    for table_name in specs:
        visit(table_name)

    # Preflight all existing schemas and seed identities before writing anything.
    existing = {t.name: t for t in BusinessTable.objects.filter(project=project)} if project else {}
    id_names = {tables.custom_key(t): t.name for t in existing.values()}
    for spec in ordered:
        table = existing.get(spec['name'])
        if table:
            portable = deepcopy(table.fields)
            for field in portable:
                if field.get('reference'):
                    ref = field['reference']
                    ref['table'] = id_names.get(ref['table'], ref['table'])
            if table.schema_busy or portable != spec['fields']:
                raise ValueError(f'{table.name} 已有结构与配置不一致或正在更新；请单独处理结构升级')
        for values in spec['rows']:
            if not table:
                continue
            record = BusinessTableKey.objects.filter(
                table=table, field=spec['seed_key'],
                value=tables.key_value(values[spec['seed_key']]),
            ).select_related('row').first()
            if record and record.row.values != values:
                raise ValueError(f'{table.name} 的基础数据 {values[spec["seed_key"]]} 与已有数据冲突')
        for field in spec['fields']:
            seen = set()
            for values in spec['rows']:
                value = values[field['key']]
                if value is None:
                    continue
                if field['unique']:
                    key = tables.key_value(value)
                    if len(key) > 255 or key in seen:
                        raise ValueError(f'{spec["name"]}.{field["key"]} 的唯一值重复或过长')
                    seen.add(key)
                    if table:
                        record = BusinessTableKey.objects.filter(
                            table=table, field=field['key'], value=key,
                        ).select_related('row').first()
                        if record and record.row.values != values:
                            raise ValueError(f'{table.name}.{field["key"]} 的唯一值与已有数据冲突')
                ref = field.get('reference')
                if ref:
                    target = specs[ref['table']]
                    planned = any(row[ref['field']] == value for row in target['rows'])
                    target_table = existing.get(ref['table'])
                    present = target_table and BusinessTableKey.objects.filter(
                        table=target_table, field=ref['field'], value=tables.key_value(value),
                    ).exists()
                    if not planned and not present:
                        raise ValueError(f'{spec["name"]}.{field["key"]} 的关联值 {value} 不存在')
    return name, project, ordered


def apply_plan(plan, report):
    name, project, ordered = plan
    if project is None:
        project = Project.objects.create(project_name=name)
        report(f'创建业务空间：{name}')
    resolved = {}
    # Do not wrap DDL in atomic(): MySQL cannot roll it back.
    for spec in ordered:
        table = BusinessTable.objects.filter(project=project, name=spec['name']).first()
        if table is None:
            fields = deepcopy(spec['fields'])
            for field in fields:
                if field.get('reference'):
                    ref = field['reference']
                    ref['table'] = tables.custom_key(resolved[ref['table']])
            table = tables.save_definition(project, {'name': spec['name'], 'fields': fields})
            report(f'创建表：{table.name}')
        else:
            report(f'跳过已有表：{table.name}')
        resolved[spec['name']] = table
        for values in spec['rows']:
            record = BusinessTableKey.objects.filter(
                table=table, field=spec['seed_key'],
                value=tables.key_value(values[spec['seed_key']]),
            ).select_related('row').first()
            if record:
                if record.row.values != values:
                    raise ValueError(f'{table.name} 的数据发生冲突，请停止其他写入后重试')
                continue
            tables.save_row(project, table.pk, {'schemaRevision': table.revision, 'values': values})
            report(f'创建基础数据：{table.name} / {values[spec["seed_key"]]}')
    return project
