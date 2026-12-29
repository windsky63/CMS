"""Presentation-only controls. Field references never create database columns."""
from django.core.exceptions import ValidationError
from django.db import transaction
from uuid import uuid4


def validate_layout(value, fields):
    if not isinstance(value,list) or sum(1 for node in value if not isinstance(node,dict) or node.get('type')!='field')>100:
        raise ValidationError('布局最多包含 100 个控件')
    if not isinstance(fields, list) or any(not isinstance(field, dict) or not isinstance(field.get('key'), str) for field in fields):
        raise ValidationError('布局需要有效的字段定义')
    keys = {field['key'] for field in fields}
    used, identifiers = set(), set()

    def text(value, limit=120):
        if not isinstance(value, str) or len(value) > limit:
            raise ValidationError('布局文字无效或过长')
        return value

    def references(items):
        if not isinstance(items, list) or len(items) > len(keys):
            raise ValidationError('布局字段无效')
        for key in items:
            if not isinstance(key, str) or key not in keys or key in used:
                raise ValidationError('布局字段不存在或被重复放置')
            used.add(key)
        return items

    result = []
    for node in value:
        if not isinstance(node, dict): raise ValidationError('布局控件无效')
        kind = node.get('type')
        identifier = text(node.get('id'))
        if not identifier or identifier in identifiers: raise ValidationError('布局控件标识重复或为空')
        identifiers.add(identifier)
        clean = {'id': identifier, 'type': kind}
        if kind == 'field':
            clean['key'] = references([node.get('key')])[0]
        elif kind == 'detail':
            source = node.get('table_id')
            field = text(node.get('field'),64)
            if type(source) is not int or source < 1 or not field:
                raise ValidationError('请选择关联子表及关联字段')
            details = [item for item in result if item['type']=='detail']
            if len(details)>=10 or any(item['table_id']==source and item['field']==field for item in details):
                raise ValidationError('明细最多 10 组且不能重复')
            clean.update(table_id=source,field=field)
            summary=node.get('summary')
            if summary is not None:
                if (not isinstance(summary,dict) or set(summary)-{'op','field','where','value'}
                        or summary.get('op') not in ('count','sum','avg','min','max','distinct')):
                    raise ValidationError('子表汇总方式无效')
                clean['summary']=summary.copy()
        elif kind == 'description':
            clean['text'] = text(node.get('text', ''), 2000)
        elif kind == 'group':
            clean['title']=text(node.get('title',''))
            result.append(clean)
            for key in references(node.get('fields',[])):
                result.append({'id':'field-'+uuid4().hex,'type':'field','key':key})
            continue
        elif kind == 'columns':
            clean['title'] = text(node.get('title', ''))
            clean['fields'] = references(node.get('fields', []))
            if kind == 'columns':
                count = node.get('columns', 2)
                if type(count) is not int or count not in (2, 3, 4): raise ValidationError('多列布局支持 2 至 4 列')
                clean['columns'] = count
        elif kind == 'tabs':
            pages = node.get('pages')
            if not isinstance(pages, list) or not 1 <= len(pages) <= 12: raise ValidationError('标签页数量须为 1 至 12')
            clean['pages'] = [{'title': text(page.get('title', '')), 'fields': references(page.get('fields', []))}
                              for page in pages if isinstance(page, dict)]
            if len(clean['pages']) != len(pages): raise ValidationError('标签页无效')
        else:
            raise ValidationError('不支持的布局控件')
        result.append(clean)
    return result


def stored_layout(table):
    from pipecloud.models import FormPresentation
    try: return table.presentation.layout
    except FormPresentation.DoesNotExist: return []


@transaction.atomic
def save_layout(table, layout):
    from pipecloud.models import FormPresentation, Project
    Project.objects.select_for_update().get(pk=table.project_id)
    config, _ = FormPresentation.objects.get_or_create(table=table, defaults={
        'columns': [field['key'] for field in table.fields], 'revision': 0})
    config.layout = layout
    config.revision += 1
    config.save(update_fields=['layout', 'revision'])
    table.presentation = config


def prune_layout(layout, fields):
    """Legacy callers may remove unused fields without sending presentation data."""
    from copy import deepcopy
    keys = {field['key'] for field in fields}
    result = []
    for node in deepcopy(layout):
        if node['type'] == 'field':
            if node['key'] not in keys: continue
        elif node['type'] == 'tabs':
            for page in node['pages']: page['fields'] = [key for key in page['fields'] if key in keys]
        elif 'fields' in node:
            node['fields'] = [key for key in node['fields'] if key in keys]
        result.append(node)
    return result
