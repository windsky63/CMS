"""Authorized structured plan queries; paths are display values, never filesystem inputs."""
from datetime import datetime
import hashlib
import json

from django.core.exceptions import ValidationError
from django.utils import timezone

from .services import Repository, role_spec
from .plan_storage import PLAN_LABELS

INTERNAL = {'record_key', 'source_file', 'common_data', 'row_index', 'sheet_name'}


def date_text(value):
    if not isinstance(value, str):
        raise ValidationError('业务日期无效')
    for pattern in ('%Y%m%d', '%Y-%m-%d'):
        try:
            return datetime.strptime(value, pattern).strftime('%Y%m%d')
        except ValueError:
            pass
    raise ValidationError('业务日期无效')


def rows(ctx, role, *, filters=None, repo=None):
    repo = repo or Repository(ctx.project, ctx.user, role)
    records = repo.rows(limit=50001, filters=filters)
    if len(records) > 50000:
        raise ValidationError('计划数据超过单次处理上限，请缩小数据范围')
    return repo, records


def plan_payload(row):
    values = row['values']
    return {'id': row['id'], 'revision': row['revision'], 'planKey': values['plan_key'],
            'planName': values['plan_name'], 'planDate': values['plan_date'], 'planFolder': values['plan_folder'],
            'name': values['plan_folder'], 'path': values['relative_path'], 'files': values.get('files') or [],
            'fileCount': values.get('file_count', 0), 'summary': values.get('summary') or {},
            'updatedAt': values.get('folder_updated_at')}


def listing(ctx, key, selected=None):
    if key not in (*PLAN_LABELS, 'all'):
        raise ValidationError('未知计划类型')
    _, records = rows(ctx, 'PlanRecord')
    today = timezone.localdate().strftime('%Y%m%d')
    sources, records_by_date = [], {}
    for plan_key in PLAN_LABELS if key == 'all' else (key,):
        plans = [plan_payload(row) for row in records if row['values'].get('plan_key') == plan_key]
        plans.sort(key=lambda plan: (date_text(plan['planDate']), plan['id']))
        by_date = records_by_date[plan_key] = {}
        for plan in plans: by_date.setdefault(plan['planDate'],[]).append(plan)
        dates = sorted({plan['planDate'] for plan in plans}, reverse=True)
        selected_date = date_text(selected) if selected else (dates[0] if dates else '')
        source = {'key': plan_key, 'name': PLAN_LABELS[plan_key], 'dates': dates, 'selectedDate': selected_date,
                  'plans': [plan for plan in plans if date_text(plan['planDate']) == selected_date], 'exists': bool(plans)}
        for group, predicate in (('today', lambda day: day == today), ('future', lambda day: day > today),
                                 ('history', lambda day: day < today)):
            source[group + 'Plans'] = [plan for plan in plans if predicate(date_text(plan['planDate']))]
            source[group + 'Count'] = len(source[group + 'Plans'])
        sources.append(source)
    dates = sorted({day for source in sources for day in source['dates']}, reverse=True)
    return {'key': key, 'name': '排产计划' if key == 'all' else PLAN_LABELS[key], 'dates': dates,
            'selectedDate': date_text(selected) if selected else (dates[0] if dates else ''), 'sources': sources,
            'timeline': [{'date': day, 'plans': [{'planKey': source['key'], 'planName': source['name'],
                'available': day in source['dates'], 'fileCount': len(records_on_day := records_by_date[source['key']].get(day,[])),
                'records': records_on_day} for source in sources]} for day in dates]}


def prepare_file(ctx, key, params):
    if key not in PLAN_LABELS:
        raise ValidationError('未知计划类型')
    folder = params.get('planFolder') or params.get('folder') or params.get('date')
    day = date_text(folder)
    formats = [day, datetime.strptime(day,'%Y%m%d').strftime('%Y-%m-%d')]
    plan_repo, records = rows(ctx, 'PlanRecord', filters={'plan_key':key,'plan_folder__in':formats})
    matches = [row for row in records if row['values'].get('plan_key') == key
               and date_text(row['values']['plan_folder']) == day]
    if len(matches) != 1:
        raise ValidationError('当前应用的计划不存在或不唯一')
    plan = matches[0]
    name = params.get('file')
    file = next((item for item in plan['values'].get('files', []) if item['name'] == name), None)
    if file is None:
        raise ValidationError('文件不属于当前计划')
    source_repo, sources = rows(ctx, 'DataSourceFile', filters={'source_type':'plan','source_key':file['sourceKey']})
    source = next((row for row in sources if row['values'].get('source_type') == 'plan'
                   and row['values'].get('source_key') == file['sourceKey']), None)
    if not source:
        raise ValidationError('计划来源不存在')
    role = 'AntiCorrosionMaterialOrderRow' if key == 'anti-corrosion' and name == '防腐材料单.xlsx' else 'WeldingPlanRow'
    repo = Repository(ctx.project, ctx.user, role)
    return {'plan_repo':plan_repo,'plan':plan,'file':file,'source_repo':source_repo,'source':source,'repo':repo,'role':role}


def resolve_file(ctx, key, params, sheet=None, *, prepared=None):
    prepared = prepared or prepare_file(ctx,key,params)
    plan_repo,plan,file,source_repo,source,repo,role = (prepared[name] for name in ('plan_repo','plan','file','source_repo','source','repo','role'))
    name = file['name']
    sheets = file.get('sheets') or []
    selected = sheet or params.get('sheet') or (sheets[0] if sheets else '')
    if selected not in sheets:
        raise ValidationError('计划工作表不存在')
    if 'records_by_sheet' in prepared: records = prepared['records_by_sheet'].get(selected,[])
    else: _,records = rows(ctx,role,repo=repo,filters={'source_file':source['values']['record_key'],'sheet_name':selected})
    selected_rows = sorted([row for row in records if row['values'].get('source_file') == source['values']['record_key']
                            and row['values'].get('sheet_name') == selected], key=lambda row: (row['values'].get('row_index') or 0, row['id']))
    signature = {'project': ctx.project.pk, 'key': key, 'file': file['sourceKey'], 'sheet': selected,
                 'plan': [plan['id'], plan['revision']], 'source': [source['id'], source['revision']],
                 'tables': [[target.table.pk, target.table.revision, target.binding['fields']] for target in (plan_repo, source_repo, repo)],
                 'rows': [[row['id'], row['revision']] for row in selected_rows]}
    version = hashlib.sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
    fields = [field for field in role_spec(role)['fields'] if field['key'] not in INTERNAL
              or role == 'AntiCorrosionMaterialOrderRow' and field['key'] == 'record_key']
    payload = {'name': name, 'path': file['path'], 'sheet': selected, 'sheets': sheets, 'version': version, 'planRevision': plan['revision'],
               'columns': [field['label'] for field in fields], 'total': len(selected_rows),
               'rows': [{field['label']: row['values'].get(field['key']) for field in fields} for row in selected_rows]}
    return plan_repo, plan, repo, selected_rows, payload


def file_payload(ctx, key, params):
    return resolve_file(ctx, key, params)[-1]
