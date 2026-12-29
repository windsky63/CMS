"""Pipe/spool and factory projections from authorized forms and confirmed geometry files."""
from collections import defaultdict
import json
import re

from django.core.exceptions import ValidationError
from django.utils import timezone
from platform_core import files
from . import plan_queries
from .models import ParseStage
from .services import Repository


def normalize(value):
    return re.sub(r'[^\w]', '', str(value or '')).upper()


def spools(ctx, params):
    versions = Repository(ctx.project, ctx.user, 'IdfModelVersion')
    current = versions.matching({'status': 'ready'}).order_by('-pk').first()
    active = {'values': versions.values(current)} if current is not None else None
    groups = defaultdict(lambda: {'welds': [], 'indices': []})
    _, welds = plan_queries.rows(ctx, 'WeldLibraryRow')
    for row in welds:
        values = row['values']; key = normalize(values.get('pipeline'))
        if not key:
            continue
        groups[key].update(lineNo=str(values.get('pipeline') or ''), unitNo=values.get('unit') or '')
        groups[key]['welds'].append({'finalWeldNo': values.get('weld_no_final'), 'initialWeldNo': values.get('weld_no_start'),
            'jointType': values.get('joint_type'), 'inchDiameter': values.get('diameter'), 'material': values.get('material'),
            'materialCode1': values.get('material_code_1'), 'materialCode2': values.get('material_code_2'),
            'librarySeq': values.get('library_seq')})
    if active:
        _, indices = plan_queries.rows(ctx, 'IdfComponent', filters={'model': active['values']['record_key']})
        for row in indices:
            values = row['values']
            key = normalize(values.get('pipeline_name') or values.get('pipeline_id'))
            groups[key].setdefault('lineNo', values.get('pipeline_name') or values.get('pipeline_id'))
            groups[key]['indices'].append(values)
    selected = params.get('structureSpool')
    if selected and selected not in groups:
        raise ValidationError('管段不属于当前应用或已更新')
    page_size = min(500, max(1, int(params.get('page_size', 300))))
    offset = max(0, int(params.get('offset', 0)))
    keys = [selected] if selected else sorted(groups)
    total = len(keys)
    output, cache = [], {}
    for key in keys[offset:offset + page_size]:
        group = groups[key]
        issues = []
        if not group['indices']:
            issues.append({'level': 'warning', 'message': '尚无匹配的已确认 IDF 空间模型，请先解析并确认模型'})
        payload = {'spoolNo': key, 'lineNo': group.get('lineNo', ''), 'unitNo': group.get('unitNo', ''),
                   'weldCount': len(group['welds']), 'welds': group['welds'], 'modelMatchCount': len(group['indices']),
                   'components': [], 'materials': [], 'issues': issues, 'issueCount': len(issues),
                   'detailsLoaded': False, 'structureLoaded': False}
        if selected == key or params.get('includeModel') == 'true':
            offset = max(0, int(params.get('component_offset', 0)))
            limit = min(2000, max(1, int(params.get('component_limit', 500))))
            for values in group['indices'][offset:offset + limit]:
                pointer = values.get('payload') or {}
                file_id = pointer.get('file_id')
                if file_id not in cache:
                    ParseStage.objects.get(project=ctx.project, file_id=file_id, status='committed')
                    _, content = files.download(ctx, file_id, 1)
                    try:
                        cache[file_id] = json.load(content)['model']
                    finally:
                        content.close()
                component = cache[file_id]['components'][pointer['index']]
                payload['components'].append(component)
                if not component.get('start') and not component.get('points'):
                    issues.append({'level': 'warning', 'message': f'元件 {component["id"]} 缺少空间坐标，保留明细但无法渲染'})
            payload.update(componentOffset=offset, componentTotal=len(group['indices']), componentLimit=limit,
                           detailsLoaded=True, structureLoaded=True, issueCount=len(issues))
        output.append(payload)
    return {'spools': output, 'total': total, 'offset': offset, 'pageSize': page_size,
            'modelAvailable': bool(active), 'modelFile': active['values']['record_key'] if active else None}


def factory(ctx):
    today = timezone.localdate().strftime('%Y%m%d')
    listing = plan_queries.listing(ctx, 'welding')
    plans = listing['sources'][0]['todayPlans']
    materials, sheets = {}, []
    for plan in plans:
        primary = next((file for file in plan['files'] if file['name'] == '管段焊口表.xlsx'), None)
        if not primary:
            continue
        params = {'planFolder': plan['planFolder'], 'file': primary['name']}
        prepared = plan_queries.prepare_file(ctx,'welding',params)
        _,records = plan_queries.rows(ctx,prepared['role'],repo=prepared['repo'],filters={'source_file':prepared['source']['values']['record_key']})
        prepared['records_by_sheet'] = defaultdict(list)
        for row in records: prepared['records_by_sheet'][row['values'].get('sheet_name')].append(row)
        for sheet in primary['sheets']:
            params = {'planFolder': plan['planFolder'], 'file': primary['name'], 'sheet': sheet}
            _, _, _, rows, payload = plan_queries.resolve_file(ctx, 'welding', params, prepared=prepared)
            sheets.append({'name': sheet, 'total': payload['total'], 'columns': payload['columns'], 'rows': payload['rows']})
            for row in rows:
                values = row['values']
                for side in (1, 2):
                    identity = values.get(f'material_unique_{side}')
                    if not identity:
                        continue
                    materials.setdefault(identity, {'uniqueCode': identity, 'materialCode': values.get(f'material_code_{side}'),
                        'materialMark': values.get(f'material_mark_{side}'), 'quantity': values.get(f'quantity_{side}'),
                        'unitName': values.get(f'unit_name_{side}'), 'paint': values.get(f'material_paint_{side}'),
                        'description': values.get(f'description_{side}'), 'diameter': values.get('diameter'),
                        'wallThickness': values.get('wall_thickness'), 'material': values.get('material')})
    return {'date': today, 'total': len(materials), 'materials': list(materials.values()),
            'weldingPlan': {'available': bool(plans), 'date': today, 'sheets': sheets}}
