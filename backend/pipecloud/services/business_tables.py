from platform_core.role_access import permission_read
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction, models as django_models
from django.db.models import Count
from pipecloud import models

from . import business_table_storage as storage

from platform_core.field_types import TYPES, STRUCTURED


class TableError(ValueError):
    pass


def builtin_tables(project):
    """Extension point for future CMS modules; no industry tables are bundled."""
    return {}


def custom_key(table):
    return f'custom:{table.pk}'


def describe(table, *, row_count=None, has_stored_rows=None, statistics=True, design_policy=None):
    from platform_core.form_layout import stored_layout
    from platform_core.form_design import policy
    return {'id': table.pk, 'key': custom_key(table), 'name': table.name, 'fields': table.fields,
            'recycleBinEnabled': table.recycle_bin_enabled, 'layout': stored_layout(table),'design_policy':policy(table) if design_policy is None else design_policy,
            'hasStoredRows': models.BusinessTableRow.all_objects.filter(table=table).exists() if has_stored_rows is None else has_stored_rows,
            'revision': table.revision, 'rowCount': None if not statistics else row_count if row_count is not None else table.row_count if hasattr(table, 'row_count') else table.rows.count()}


def target_descriptor(project, key):
    if key.startswith('custom:'):
        try:
            from platform_core.form_access import resolve
            table = resolve(project, int(key.split(':')[1]))
        except (ValueError, models.BusinessTable.DoesNotExist):
            raise TableError('关联目标表不存在或不属于当前项目')
        if table.schema_busy:
            raise TableError('目标表结构正在更新，请稍后重试')
        if key != custom_key(table):
            raise TableError('关联目标表标识无效')
        from platform_core.record_context import current
        from platform_core.data_access import readable_fields
        visible=readable_fields(project,current().actor,table)
        return {'key': key, 'name': table.name, 'fields': [f for f in table.fields if f['key'] in visible], 'table': table}
    spec = builtin_tables(project).get(key)
    if not spec:
        raise TableError('关联目标表不存在')
    name, query, lookup, model = spec
    field = lookup.split('__')[-1]
    label = '库序号' if field == 'library_seq' else str(model._meta.get_field(field).verbose_name)
    return {'key': key, 'name': name, 'fields': [{'key': field, 'label': label, 'type': 'text', 'unique': True, 'required': True}], 'query': query, 'lookup': lookup, 'model': model}


@permission_read()
def catalog(project, *, statistics=True, summary=False):
    builtins = []
    for key in builtin_tables(project):
        item = target_descriptor(project, key)
        builtins.append({key: item[key] for key in ('key', 'name', 'fields')})
    from platform_core.form_access import accessible, describe_access
    from platform_core.record_context import current
    from platform_core import data
    actor=current().actor
    from platform_core.descriptions import catalog_descriptions
    tables=accessible(project,actor).order_by('id')
    if summary:tables=tables.select_related(None).only('id','project_id','name','revision')
    custom=catalog_descriptions(project,actor,list(tables),statistics=statistics,summary=summary)
    targets=[] if summary else [*builtins, *(custom if statistics else [{key:item[key] for key in ('key','name','fields')} for item in custom])]
    return {'tables': custom, 'targets': targets}


def validate_fields(project, fields, table=None):
    if not isinstance(fields, list) or not 1 <= len(fields) <= 80:
        raise TableError('请定义 1 至 80 个字段')
    result, keys, labels = [], set(), set()
    for raw in fields:
        if not isinstance(raw, dict):
            raise TableError('字段定义无效')
        key, label, kind = raw.get('key', ''), str(raw.get('label') or '').strip(), raw.get('type', 'text')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', key) or key in keys or '__' in key or key in {*dir(django_models.Model), 'id', 'pk', 'objects'}:
            raise TableError('字段标识须以小写字母开头，且不能重复')
        if not label or len(label) > 120 or label in labels or kind not in TYPES:
            raise TableError('字段名称或类型无效，字段名称不能重复')
        field = {'key': key, 'label': label, 'type': kind, 'required': bool(raw.get('required')), 'unique': bool(raw.get('unique'))}
        if 'serial' in raw:
            from platform_core.serial_numbers import configure
            configure(field, raw, table)
        from platform_core.field_limits import configure as configure_limits
        configure_limits(field,raw)
        if 'query_index' in raw and type(raw['query_index']) is not bool:raise TableError('查询加速设置无效')
        if raw.get('query_index'):
            if kind not in {'number','integer','money','date','datetime','member'}:raise TableError('查询加速适用于数值、日期和人员字段')
            field['query_index']=True
        if 'layout' in raw:
            layout = raw['layout']
            if (not isinstance(layout, dict) or 'span' not in layout or set(layout) - {'span','start_row'}
                    or type(layout['span']) is not int or layout['span'] not in (12, 6, 4, 3)
                    or ('start_row' in layout and type(layout['start_row']) is not bool)):
                raise TableError('字段布局须为整行、半行、三分之一行或四分之一行')
            field['layout'] = {'span': layout['span']}
            if layout.get('start_row'): field['layout']['start_row'] = True
        if raw.get('lookup'):field['lookup']=raw['lookup']
        if kind in STRUCTURED and (field['unique'] or raw.get('reference')):raise TableError('JSON 和附件字段不能作为唯一键或关联键')
        if kind=='enum':
            options=raw.get('options')
            if not isinstance(options,list) or not 1<=len(options)<=100 or any(not isinstance(item,str) or not item.strip() or len(item)>120 for item in options) or len(set(options))!=len(options):raise TableError('枚举需要 1 至 100 个不重复选项')
            field['options']=options
        if kind=='dictionary':
            from platform_core.directory import dictionary
            from django.db import connection
            config=raw.get('dictionary')
            if not isinstance(config,dict) or set(config)!={'scope','code'} or config['scope'] != 'global' or not isinstance(config['code'],str):raise TableError('请选择跨应用公共字典')
            selected_dictionary=dictionary(project,config,lock=connection.in_atomic_block)
            field['dictionary']={'scope':config['scope'],'code':selected_dictionary.code}
        if raw.get('control'):
            from platform_core.registry import field_control
            control = field_control(raw['control']) if isinstance(raw['control'], str) else None
            if not control or control['base_type'] != kind: raise TableError('字段控件未启用或基础类型不匹配')
            field['control'] = raw['control']
            if control.get('options_validator'):
                from django.utils.module_loading import import_string
                from django.core.exceptions import ValidationError
                try:field['control_options']=import_string(control['options_validator'])(raw.get('control_options',{}))
                except (ValidationError,ValueError,TypeError) as exc:raise TableError(str(exc)) from exc
        reference = raw.get('reference')
        if reference:
            if not isinstance(reference, dict) or not isinstance(reference.get('table'), str):
                raise TableError('关联配置无效')
            tree = bool(table and reference['table']==custom_key(table))
            if tree and (reference.get('tree') is not True or field['required'] or field['unique']
                         or kind!='text' or any(f.get('reference',{}).get('tree') for f in result)):
                raise TableError('同表仅可设置一个可空、非唯一的文本父级字段')
            target = target_descriptor(project, reference['table'])
            target_field = next((f for f in target['fields'] if f['key'] == reference.get('field') and f['unique']), None)
            if not target_field:
                raise TableError('关联必须指向目标表的唯一键')
            if target_field['type'] != kind:
                raise TableError(f'{label}的类型与目标键类型不一致')
            field['reference'] = {'table': reference['table'], 'field': target_field['key']}
            if tree:
                field['reference']['tree']=True
            if 'candidate' in reference:
                condition=reference['candidate']
                if not isinstance(condition,dict) or set(condition)!={'field','value'} or 'table' not in target:
                    raise TableError('候选条件无效')
                source=next((f for f in target['fields'] if f['key']==condition['field']),None)
                if not source or source['type'] not in ('text','enum','boolean','date','money','integer','number') or source.get('control'):
                    raise TableError('候选条件字段无效')
                field['reference']['candidate']={'field':source['key'],'value':normalize(dict(source,required=True),condition['value'])}
        if kind == 'member' and raw.get('initial') == {'mode':'actor'} and not (field.get('lookup') or raw.get('reference') or field.get('control')):
            field['initial'] = {'mode':'actor'}
        elif 'initial' in raw:
            initial = raw['initial']
            if (kind not in {'text','enum','integer','number','money','boolean','date','datetime'}
                    or any(field.get(k) for k in ('serial','unique','reference','lookup','control'))
                    or not isinstance(initial, dict)):
                raise TableError('该字段不支持新建默认值')
            if (initial == {'mode': 'today'} and kind == 'date') or (initial == {'mode': 'now'} and kind == 'datetime'):
                field['initial'] = initial
            elif set(initial) == {'mode','value'} and initial['mode'] == 'fixed':
                field['initial'] = {'mode':'fixed', 'value':normalize(dict(field,required=True),initial['value'])}
                from platform_core.field_limits import check
                check(field,field['initial']['value'])
            else:
                raise TableError('默认值设置无效')
        keys.add(key); labels.add(label); result.append(field)
    from platform_core.field_linkage import validate as validate_linkage
    from platform_core.serial_numbers import validate_sources
    validate_sources(result)
    from platform_core.field_conditions import configure as configure_conditions
    configure_conditions(result, fields)
    validate_linkage(project,result)
    for f in result:
        relation=f.get('reference',{})
        if relation.get('tree') and not any(k['key']==relation['field'] and k['unique'] and k['required'] and k['type']=='text' for k in result):
            raise TableError('父级必须引用本表必填的唯一文本字段')
    if len({f['lookup']['source'] for f in result if f.get('lookup',{}).get('live')})>5:
        raise TableError('实时展示最多使用五个关联来源')
    if not any(f['unique'] and f['required'] for f in result):
        raise TableError('每张表至少需要一个必填的唯一键')
    if table:
        by_key = {field['key']: field for field in result}
        for old in table.fields:
            if old.get('unique') and (old['key'] not in by_key or not by_key[old['key']]['unique']):
                raise TableError(f'唯一键字段“{old["label"]}”不能删除或取消唯一性')
    return result


def save_definition(project, payload, table_id=None, *, creation_callback=None):
    from platform_core.form_layout import validate_layout, save_layout, stored_layout, prune_layout
    layout = validate_layout(payload['layout'], payload.get('fields', [])) if 'layout' in payload else None
    if table_id and creation_callback is not None: raise TableError('创建回调不能用于修改已有表单')
    from platform_core.record_context import current
    from platform_core.role_access import require
    if current().actor is not None:
        table = models.BusinessTable.objects.filter(pk=table_id, project=project).first() if table_id else None
        if table_id and table is None: raise TableError('表不存在或只能由所属应用设计')
        require(current().actor, project, 'form.design', table, whole=table is None)
    for node in layout or []:
        if node['type'] == 'detail':
            if not table_id:
                raise TableError('请先保存主表并建立子表关联')
            from platform_core.form_access import accessible
            child = accessible(project,current().actor).filter(project=project,pk=node['table_id']).first()
            if not child or not any(f['key']==node['field'] and (f.get('reference') or {}).get('table')==f'custom:{table_id}' for f in child.fields):
                raise TableError('子表不存在、不可访问或未关联当前主表')
            if node.get('summary'):
                from platform_core.master_detail import validate_summary
                validate_summary(child,node['summary'])
    old = models.BusinessTable.objects.filter(project=project, pk=table_id).values('name', 'fields', 'revision', 'recycle_bin_enabled').first() if table_id else None
    table = _save_definition(project, payload, table_id, creation_callback=creation_callback)
    if layout is None:
        previous_layout = stored_layout(table)
        cleaned_layout = prune_layout(previous_layout, table.fields)
        if cleaned_layout != previous_layout: layout = cleaned_layout
    try:
        storage.sync_structure(table, old['fields'] if old else None)
    except Exception:
        if old:
            models.BusinessTable.objects.filter(pk=table.pk).update(**old, schema_busy=False)
        else:
            models.BusinessTable.objects.filter(pk=table.pk).delete()
        raise
    if layout is not None: save_layout(table, layout)
    if old and old['fields'] != table.fields:
        from platform_core.list_views import list_views
        presentation = models.FormPresentation.objects.filter(table=table).first()
        if presentation and presentation.views:
            valid = list_views(presentation.views, table.fields, prune=True)
            if valid != presentation.views:
                presentation.views = valid
                presentation.revision += 1
                presentation.save(update_fields=['views', 'revision'])
            table.presentation = presentation
    models.BusinessTable.objects.filter(pk=table.pk).update(schema_busy=False)
    table.schema_busy = False
    if payload.get('emptyTrashVersion') is not None:
        from platform_core.record_lifecycle import empty_and_disable
        from platform_core import trash_jobs
        if trash_jobs.large(table):
            table.cleanup_job_id = trash_jobs.enqueue(project, current().actor, table, payload['emptyTrashVersion']).pk
        else:
            empty_and_disable(project, current().actor, table, payload['emptyTrashVersion'])
    return table


@transaction.atomic
def delete_definition(project, table_id, revision):
    models.Project.objects.select_for_update().get(pk=project.pk)
    table = models.BusinessTable.objects.get(pk=table_id)
    from platform_core.form_design import assert_action
    assert_action(table,'delete')
    from platform_core.record_context import current
    from platform_core.role_access import require
    if current().actor is not None: require(current().actor, project, 'form.delete', table)
    if table.project_id != project.pk:
        raise TableError('共享表单只能由所属应用删除')
    if revision != table.revision:
        raise TableError('表结构已更新，请刷新后重试')
    if table.schema_busy:
        raise TableError('表结构正在更新，请稍后重试')
    from platform_core.models import StoredFile
    if StoredFile.objects.filter(table=table).exists():
        raise TableError('表单仍有专属文件，请先删除文件并在保留期后统一清理')
    for other in models.BusinessTable.objects.exclude(pk=table.pk):
        if any((field.get('reference') or {}).get('table') == custom_key(table) for field in other.fields):
            raise TableError(f'表仍被“{other.name}”关联，请先解除关联')
    table.delete()


def validate_definition(project, payload, table=None):
    """Validate a complete design without writing metadata or changing SQL columns."""
    if payload.get('emptyTrashVersion') is not None and payload.get('recycleBinEnabled') is not False:
        raise TableError('只有关闭回收站时可以清空记录')
    if 'recycleBinEnabled' in payload and type(payload['recycleBinEnabled']) is not bool:
        raise TableError('回收站开关必须为布尔值')
    name = str(payload.get('name') or '').strip()
    if not name or len(name) > 120:
        raise TableError('请填写有效表名')
    if models.BusinessTable.objects.filter(project=project, name=name).exclude(pk=table.pk if table else None).exists():
        raise TableError('当前项目中已有同名表')
    fields = validate_fields(project, payload.get('fields'), table)
    by_key = {f['key']: f for f in fields}
    if table:
        if models.BusinessTableRow.all_objects.filter(table=table).exists():
            for old in table.fields:
                new = by_key.get(old['key'])
                def structure(field):
                    return (field['type'],field['required'],field['unique'],field.get('dictionary'),
                            {k:v for k,v in field.get('reference',{}).items() if k!='candidate'},
                            {k:v for k,v in field.get('lookup',{}).items() if k!='live'})
                if not new or bool(old.get('serial')) != bool(new.get('serial')) or structure(new)!=structure(old):
                    raise TableError('已有数据的字段只能修改显示名称；可新增非必填字段')
                if old['type']=='enum' and not set(old['options'])<=set(new['options']):raise TableError('已有数据时不能移除枚举选项')
                if new.get('control') and (new.get('control')!=old.get('control') or new.get('control_options')!=old.get('control_options')):
                    for row in models.BusinessTableRow.all_objects.filter(table=table).only('values').iterator(chunk_size=200):
                        try:normalize(new,row.values.get(old['key']))
                        except (TableError,ValueError):raise TableError('已有记录不符合新控件约束，请先处理历史数据')
            old_keys = {f['key'] for f in table.fields}
            if any(f['required'] for f in fields if f['key'] not in old_keys):
                raise TableError('已有数据的表只能新增非必填字段')
        for other in models.BusinessTable.objects.exclude(pk=table.pk):
            sources={f['key'] for f in other.fields if (f.get('reference') or {}).get('table')==custom_key(table)}
            for field in other.fields:
                lookup=field.get('lookup') or {}
                if lookup.get('source') in sources:
                    remote=by_key.get(lookup['field'])
                    if not remote or remote['type']!=field['type'] or remote.get('lookup'):
                        raise TableError('字段已用于其他表单的关联带入，请先调整依赖')
                ref = field.get('reference') or {}
                if ref.get('table') == custom_key(table):
                    target = by_key.get(ref['field'])
                    if not target or not target['unique'] or target['type'] != field['type']:
                        raise TableError(f'键被“{other.name}”使用，不能删除或修改其类型')
        changed={f['key'] for f in table.fields if f['key'] not in by_key or by_key[f['key']]['type']!=f['type']}
        if changed:
            from platform_core.models import FormBehavior
            config=FormBehavior.objects.filter(table=table).first()
            if config:
                import ast
                used=set(config.formulas)
                for expression in config.formulas.values():
                    used.update(n.id for n in ast.walk(ast.parse(expression,mode='eval')) if isinstance(n,ast.Name))
                for rule in config.rules:
                    used.update((rule['field'],rule.get('other_field')))
                for action in config.transitions.values():
                    used.update(action.get('set',{}))
                if changed & used:
                    raise TableError('字段已用于公式、校验或业务动作，请先调整业务规则')
            for presentation in models.FormPresentation.objects.filter(table__project=project):
                for node in presentation.layout:
                    if node.get('table_id')==table.pk and node.get('type')=='detail':
                        summary=node.get('summary') or {}
                        if changed & {node['field'],summary.get('field'),summary.get('where')}:
                            raise TableError('字段已用于内嵌子表或汇总，请先调整主表布局')
    from platform_core.form_design import assert_definition
    assert_definition(table,fields)
    return name, fields


@transaction.atomic
def _save_definition(project, payload, table_id=None, *, creation_callback=None):
    models.Project.objects.select_for_update().get(pk=project.pk)
    table = models.BusinessTable.objects.filter(project=project, pk=table_id).first() if table_id else None
    if table_id and not table:
        raise TableError('表不存在')
    if table and table.schema_busy:
        raise TableError('表结构正在更新，请稍后重试')
    if table and payload.get('revision') != table.revision:
        raise TableError('表结构已更新，请刷新后重试')
    name, fields = validate_definition(project, payload, table)
    if payload.get('emptyTrashVersion') is not None:
        from platform_core.record_context import current
        from platform_core.record_lifecycle import check_empty_request
        check_empty_request(project, current().actor, table, payload['emptyTrashVersion'])
    if table:
        if payload.get('emptyTrashVersion') is None:
            table.recycle_bin_enabled = payload.get('recycleBinEnabled', table.recycle_bin_enabled)
        table.name, table.fields, table.revision = name, fields, table.revision + 1
        table.schema_busy = True
        table.save()
    else:
        table = models.BusinessTable.objects.create(project=project, name=name, fields=fields, recycle_bin_enabled=payload.get('recycleBinEnabled', False), schema_busy=True)
        if creation_callback is not None: creation_callback(table)
    return table


def normalize(field, value):
    normalized = _normalize_base(field, value)
    if field.get('control'):
        from platform_core.registry import field_control
        from django.utils.module_loading import import_string
        from django.core.exceptions import ValidationError
        control = field_control(field['control'])
        if not control: raise TableError('该表单使用的字段控件插件未启用')
        if control.get('validator') and normalized is not None:
            try: normalized = import_string(control['validator'])(normalized)
            except (ValidationError, ValueError) as exc: raise TableError(str(exc)) from exc
        if control.get('field_validator'):
            try:normalized=import_string(control['field_validator'])(field,normalized)
            except (ValidationError,ValueError) as exc:raise TableError(str(exc)) from exc
    return _normalize_base(field, normalized)


def _normalize_base(field, value):
    if value is None or value == '' and field['type']!='json':
        if field['required']:
            raise TableError(f'{field["label"]}为必填项')
        return None
    try:
        if field['type'] not in {'text','number','date','boolean'}:
            from platform_core.field_types import normalize as native_normalize
            return native_normalize(field,value)
        if field['type'] == 'boolean':
            if type(value) is not bool:
                raise ValueError()
            return value
        if field['type'] == 'number':
            if isinstance(value, bool):
                raise ValueError()
            number = Decimal(str(value))
            if not number.is_finite() or len(str(value)) > 100:
                raise ValueError()
            if number.adjusted() > 25 or number.as_tuple().exponent < -12 or number.as_tuple().exponent > 25:
                raise ValueError()
            text = format(number, 'f')
            return (text.rstrip('0').rstrip('.') if '.' in text else text) if number else '0'
        if field['type'] == 'date':
            return date.fromisoformat(str(value)).isoformat()
        if not isinstance(value, (str, int, float)) or isinstance(value, bool):
            raise ValueError()
        text = str(value).strip()
        if not text and field['required']:
            raise ValueError()
        if len(text) > 10000:
            raise ValueError()
        return text or None
    except (ValueError, TypeError, InvalidOperation, OverflowError):
        raise TableError(f'{field["label"]}的值不符合字段类型')


def key_value(value):
    return str(value).lower() if type(value) is bool else str(value)


def resolve_reference(project, reference, value):
    target = target_descriptor(project, reference['table'])
    if 'table' in target:
        from platform_core.record_context import current
        from platform_core.data_access import scoped_rows
        if reference['field'] not in {f['key'] for f in target['fields']}:
            from django.core.exceptions import PermissionDenied
            raise PermissionDenied('关联字段不可访问')
        rows=scoped_rows(project,current().actor,target['table'])
        record = models.BusinessTableKey.objects.filter(table=target['table'], field=reference['field'], value=key_value(value), row__in=rows).select_related('row').first()
        if not record:
            raise TableError(f'“{target["name"]}”中找不到关联键 {value}')
        return target, record.row
    query = target['query'].filter(**{target['lookup']: value})
    records = list(query[:2])
    if len(records) != 1:
        raise TableError(f'“{target["name"]}”中关联键 {value}不存在或不唯一')
    return target, records[0]


def prepare_row_values(project, table, payload, row=None):
    """Shared validation for ordinary edits and bounded, create-only batches."""
    if table.schema_busy:
        raise TableError('表结构正在更新，请稍后重试')
    if payload.get('schemaRevision') != table.revision:
        raise TableError('表结构已更新，请刷新后填写')
    if row and payload.get('revision') != row.revision:
        raise TableError('记录已被修改，请刷新后重试')
    raw = payload.get('values')
    if not isinstance(raw, dict) or set(raw) - {f['key'] for f in table.fields}:
        raise TableError('记录字段无效')
    if row is None:
        from django.utils import timezone
        raw = raw.copy()
        for field in table.fields:
            initial = field.get('initial')
            if initial and field['key'] not in raw:
                mode = initial['mode']
                if mode == 'actor':
                    from platform_core.record_context import current
                    context = current()
                    if not context.source.startswith('public_form:'):
                        raw[field['key']] = getattr(context.actor,'pk',None)
                    continue
                raw[field['key']] = (timezone.localdate().isoformat() if mode == 'today' else
                                     timezone.now().isoformat() if mode == 'now' else initial['value'])
    from platform_core import record_rules, record_lifecycle
    previous = record_lifecycle.snapshot(row) if row else {}
    config = record_rules.behavior(table)
    calculated = set(config.formulas) if config else set()
    calculated.update(field['key'] for field in table.fields if field.get('lookup') or field.get('serial'))
    values = {f['key']: normalize(dict(f, required=False) if f['key'] in calculated else f, raw.get(f['key'])) for f in table.fields}
    from platform_core.field_linkage import prepare as prepare_linkage
    values = prepare_linkage(project,table,values)
    values = record_rules.prepare(table, values)
    for field in table.fields:
        if field.get('serial'):
            from platform_core.serial_numbers import assign
            assign(table, field, raw, values, row)
    values = {f['key']: normalize(f, values[f['key']]) for f in table.fields}
    from platform_core.directory import validate_record as validate_directory_fields
    from platform_core.field_conditions import validate as validate_conditions
    from platform_core.field_limits import check
    for field in table.fields:
        check(field,values[field['key']])
    validate_conditions(table.fields,values)
    validate_directory_fields(table,values,previous.get('values',{}))
    record_lifecycle.check_before(project, table, values, row)
    return values, previous


def create_rows(project, table_id, payloads):
    """Create at most 500 records through the common validation and audit contract."""
    from platform_core.batch_writes import create_rows as create
    return create(project, table_id, payloads)


def update_rows(project, table_id, payloads):
    """Patch up to 500 existing records, preserving revisions and mutation rules."""
    from platform_core.batch_writes import update_rows as update
    return update(project, table_id, payloads)


@transaction.atomic
def save_row(project, table_id, payload, row_id=None):
    from platform_core.form_access import resolve
    table = resolve(project, table_id, write=True)
    from platform_core.write_preparation import prepared_table
    if prepared_table(project,table_id) is None:models.Project.objects.select_for_update().get(pk=table.project_id)
    table = resolve(project, table_id, write=True)
    row = models.BusinessTableRow.objects.filter(table=table, pk=row_id).first() if row_id else None
    if row_id and not row:
        raise TableError('记录不存在')
    values, previous = prepare_row_values(project, table, payload, row)
    if row:
        for link in row.incoming_links.select_related('source__table'):
            field = next(f for f in link.source.table.fields if f['key'] == link.field)
            target_key = field['reference']['field']
            if row.values.get(target_key) != values.get(target_key):
                raise TableError('该键已被其他记录关联，不能修改')
    for field in table.fields:
        value = values[field['key']]
        if field['unique'] and value is not None:
            text = key_value(value)
            if len(text) > 255:
                raise TableError('唯一键最多为 255 个字符')
            if models.BusinessTableKey.objects.filter(table=table, field=field['key'], value=text).exclude(row=row).exists():
                raise TableError(f'{field["label"]}不能重复')
    links = []
    for field in table.fields:
        if field.get('reference') and values[field['key']] is not None:
            target, target_row = resolve_reference(project, field['reference'], values[field['key']])
            if 'table' in target:
                if field['reference'].get('tree'):
                    ancestor=target_row.pk
                    visited={row.pk} if row else set()
                    for _ in range(64):
                        if ancestor in visited:
                            raise TableError('父级关联形成循环')
                        visited.add(ancestor)
                        ancestor=models.BusinessTableLink.objects.filter(source_id=ancestor,field=field['key']).values_list('target_id',flat=True).first()
                        if ancestor is None:
                            break
                    else:
                        raise TableError('父级路径超过 64 层')
                links.append((field['key'], target_row))
    if row:
        row.values, row.revision = values, row.revision + 1
        row.save()
        row.keys.all().delete(); row.links.all().delete()
    else:
        row = models.BusinessTableRow.objects.create(table=table, values=values)
    models.BusinessTableKey.objects.bulk_create([models.BusinessTableKey(table=table, row=row, field=f['key'], value=key_value(values[f['key']])) for f in table.fields if f['unique'] and values[f['key']] is not None])
    models.BusinessTableLink.objects.bulk_create([models.BusinessTableLink(source=row, field=key, target=target) for key, target in links])
    storage.write_row(table, row)
    from platform_core.files import sync_record
    sync_record(project,table,row,previous.get('values',{}))
    from platform_core import record_lifecycle
    record_lifecycle.after_save(project, table, row, previous)
    return row


def record_payload(row):
    metadata = getattr(row, 'platform_metadata', None)
    return {'id': row.pk, 'values': row.values, 'revision': row.revision, 'state': metadata.state if metadata else 'draft'}
