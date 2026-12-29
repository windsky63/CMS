"""Commit generated plans through CMS services; never write legacy ORM tables."""
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.utils import timezone
import pandas as pd
from platform_core import files as file_service

from . import form_frames
from .plan_algorithms import _master_defaults_from_row, _merge_master_defaults, MASTER_BOOLEAN_STATUS_FIELDS
from .preschedule_jobs import project_process_sequence
from .services import Repository, role_spec

PLAN_LABELS = {'anti-corrosion': '防腐', 'cutting': '下料', 'welding': '焊接'}
PRIMARY_NAMES = {'cutting': '下料排产单.xlsx', 'welding': '管段焊口表.xlsx', 'anti-corrosion': '防腐焊口单.xlsx'}


def _save_master(ctx, output, frame):
    if output.get('master') is False or (output['plan_key'] == 'anti-corrosion' and output['file_name'] != PRIMARY_NAMES['anti-corrosion']):
        return
    repo = Repository(ctx.project, ctx.user, 'MasterScheduleRow')
    current = form_frames.state()
    if not hasattr(current, 'master_rows'):
        current.master_rows = {row['values']['library_seq']: row for row in repo.rows(limit=50001)}
    existing = current.master_rows
    sequence = project_process_sequence(ctx.project)
    first_stage = 'anti-corrosion' if sequence == 'coating_before_welding' else 'cutting'
    date_field = {'anti-corrosion': 'anti_corrosion_date', 'cutting': 'cut_date', 'welding': 'weld_date'}
    common = {row['values']['library_seq']: row['values']['record_key'] for row in form_frames.read('WeldCommonData')}
    identities = [str(raw.get('库序号') or '').strip() for raw in frame if str(raw.get('库序号') or '').strip()]
    sequential = len(identities) != len(set(identities))
    pending = []
    def remember(saved):
        values = repo.values(saved)
        existing[values['library_seq']] = {'id': saved.pk, 'revision': saved.revision, 'values': values}
    for raw in frame:
        library_seq = str(raw.get('库序号') or '').strip()
        if not library_seq:
            continue
        defaults = _master_defaults_from_row(raw, output['plan_key'], output['plan_date'])
        old = existing.get(library_seq)
        if old:
            values = _merge_master_defaults(SimpleNamespace(**old['values']), defaults)
            values = {key: value for key, value in values.items() if key not in MASTER_BOOLEAN_STATUS_FIELDS}
        else:
            values = {key: False if key in MASTER_BOOLEAN_STATUS_FIELDS and value is None else value for key, value in defaults.items()}
            values['library_seq'] = library_seq
            if library_seq in common:
                values['common_data'] = common[library_seq]
        if output['plan_key'] == first_stage and (not old or not old['values'].get('production_start_stage')):
            values['production_start_stage'] = output['plan_key']
            values['production_start_date'] = defaults.get(date_field[output['plan_key']], '')
        if sequential:
            remember(repo.save(values, row_id=old['id'] if old else None, revision=old['revision'] if old else None,
                               schema_revision=repo.table.revision, source='pipecloud.plan'))
        else:
            pending.append({'values': values, 'id': old['id'] if old else None, 'revision': old['revision'] if old else None})
    if not sequential:
        for saved in repo.save_batches(pending, schema_revision=repo.table.revision, source='pipecloud.plan'):
            remember(saved)


def save_outputs(ctx, outputs, stage):
    plans = Repository(ctx.project, ctx.user, 'PlanRecord')
    pairs = {(item['plan_key'], item['plan_date']) for item in outputs if item.get('record', True)}
    for old in plans.rows(limit=50001):
        if (old['values'].get('plan_key'), old['values'].get('plan_date')) in pairs:
            raise ValidationError('目标日期已有正式计划，请先核对并撤回已有计划，当前未覆盖任何记录')
    sources = Repository(ctx.project, ctx.user, 'DataSourceFile')
    source_keys = {row['values'].get('source_key') for row in sources.rows(limit=50001) if row['values'].get('source_type') == 'plan'}
    grouped = {}
    for output in outputs:
        key, date, name = output['plan_key'], output['plan_date'], output['file_name']
        if key not in PLAN_LABELS:
            raise ValidationError('暂存结果包含不支持的计划类型')
        source_key = f'{key}:{date}:{name}'
        if source_key in source_keys:
            raise ValidationError('目标计划来源已存在，请先核对原有记录')
        path = f'erp://plans/{key}/{date}/{name}'
        identity = form_frames._source('plan', source_key, name, path)
        source_row = sources.table.rows.get(**{f'values__{sources.binding["fields"]["record_key"]}': identity})
        file_service.link(ctx, stage.file_id, source_row.pk, sources.binding['fields']['relative_path'])
        role = 'AntiCorrosionMaterialOrderRow' if key == 'anti-corrosion' and name == '防腐材料单.xlsx' else 'WeldingPlanRow'
        all_rows = []
        text_labels = {field['label'] for field in role_spec(role)['fields'] if field['type'] == 'text'}
        for sheet, data in output['sheets'].items():
            if any(isinstance(value, bool) and key in text_labels for row in data['rows'] for key, value in row.items()):
                raise ValidationError('布尔状态与计划字段类型不一致，请先修正字段定义，当前未保存计划')
            rows = [{**{key: str(value) if key in text_labels and value is not None and not isinstance(value, str) else value
                         for key, value in row.items()}, '计划文件夹': date, '计划日期': date} for row in data['rows']]
            form_frames._write_frame(role, identity, sheet, pd.DataFrame(rows, columns=list(dict.fromkeys([*data['columns'], '计划文件夹', '计划日期']))))
            all_rows.extend(rows)
        _save_master(ctx, output, all_rows)
        if output.get('record', True):
            grouped.setdefault((key, date), []).append({'name': name, 'path': path, 'sourceKey': source_key,
                'sheets': list(output['sheets']), 'stageFile': output['id'], 'file_id': stage.file_id,
                'updatedAt': timezone.now().timestamp()})
    records = []
    for (key, date), files in grouped.items():
        row_count = sum(len(data['rows']) for output in outputs if (output['plan_key'], output['plan_date']) == (key, date)
                        for data in output['sheets'].values())
        row = plans.save({'plan_key': key, 'plan_name': PLAN_LABELS[key], 'plan_date': date, 'plan_folder': date,
                          'relative_path': f'erp://plans/{key}/{date}', 'file_count': len(files), 'files': files,
                          'folder_updated_at': timezone.now().timestamp(), 'summary': {'rowCount': row_count}},
                         schema_revision=plans.table.revision, source='pipecloud.plan')
        records.append(row.pk)
    return {'ok': True, 'recordIds': records, 'savedFiles': [
        {'planKey': key, 'planDate': date, 'fileName': item['name']} for (key, date), items in grouped.items() for item in items]}
