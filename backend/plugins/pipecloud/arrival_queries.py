"""Original arrival screens, backed by authorized CMS form records."""
from collections import defaultdict
from datetime import datetime, time, timedelta
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.utils import timezone
from platform_core.models import FileVersion
from .models import ArrivalImport
from .services import Repository, role_spec
from .arrivals import decimal, file_payload


def materials(ctx, source_keys=None):
    repo = Repository(ctx.project, ctx.user, 'ArrivalMaterialRow')
    if source_keys is None:
        source_keys = set(ArrivalImport.objects.filter(project=ctx.project, withdrawn_at__isnull=True).values_list('source_key', flat=True))
    records = repo.rows(limit=50001, filters={'source_file__in':list(source_keys)})
    if len(records)>50000: raise ValidationError('到货明细超过单次统计上限，请使用 CMS 表单查询')
    return [row['values'] for row in records]


def is_pipe(row):
    return row.get('unit') == '米' or row.get('name') == '管子' or row.get('material_category') == '直管'


def quantity(row):
    actual = decimal(row.get('actual_arrival_qty'))
    return actual if actual > 0 else decimal(row.get('shipment_qty'))


def summary(rows):
    return {'materialRows': len(rows), 'pipeRows': sum(is_pipe(row) for row in rows),
            'fittingRows': sum(not is_pipe(row) for row in rows),
            'pipeCount': sum(int(decimal(row.get('actual_arrival_count') or row.get('pipe_count'))) for row in rows if is_pipe(row)),
            'totalQuantity': float(sum((quantity(row) for row in rows), decimal(0)))}


def files(ctx, include_withdrawn=False):
    receipts = ArrivalImport.objects.filter(project=ctx.project).select_related('file').prefetch_related(
        Prefetch('file__versions', queryset=FileVersion.objects.filter(number=1), to_attr='_arrival_original_versions')).order_by('-pk')
    if not include_withdrawn: receipts = receipts.filter(withdrawn_at__isnull=True)
    rows = [file_payload(item) for item in receipts]
    return {'path': f'erp://apps/{ctx.project.pk}/arrival', 'files': rows, 'total': len(rows)}


def detail(ctx, name=None, sheet=None, today=False):
    receipts = ArrivalImport.objects.filter(project=ctx.project, withdrawn_at__isnull=True).select_related('file').order_by('-pk')
    if name: receipts = receipts.filter(file__name=name)
    if today:
        day=timezone.localdate()
        start=timezone.make_aware(datetime.combine(day,time.min))
        end=timezone.make_aware(datetime.combine(day+timedelta(days=1),time.min))
        selected = list(receipts.filter(created_at__gte=start,created_at__lt=end))
    else:
        latest=receipts.first()
        if latest is None: raise ValidationError('到货单不存在或已撤销')
        selected = [latest]
    rows = materials(ctx, {item.source_key for item in selected})
    sheets = list(dict.fromkeys(row.get('sheet_name', '') for row in rows))
    selected_sheet = sheet or (sheets[0] if sheets else '')
    if sheet and sheet not in sheets: raise ValidationError('到货工作表不存在')
    chosen = rows if today else [row for row in rows if row.get('sheet_name', '') == selected_sheet]
    fields = [field for field in role_spec('ArrivalMaterialRow')['fields'] if field['key'] not in {'record_key', 'source_file', 'sheet_name', 'row_index'}]
    return {'file': file_payload(selected[0]) if selected else None, 'date': timezone.localdate().isoformat(),
            'sheet': selected_sheet, 'sheets': sheets, 'columns': [field['label'] for field in fields],
            'rows': [{field['label']: row.get(field['key']) for field in fields} for row in chosen],
            'total': len(chosen), 'summary': summary(chosen)}


def dashboard(ctx):
    actual = {}; date_stats = defaultdict(lambda: {'quantity': decimal(0), 'rowCount': 0, 'pipeCount': 0})
    dates = {item.source_key: timezone.localtime(item.created_at).date().isoformat() for item in ArrivalImport.objects.filter(project=ctx.project, withdrawn_at__isnull=True)}
    for row in materials(ctx, set(dates)):
        kind = 'pipe' if is_pipe(row) else 'other'; code = row.get('material_code_ncc')
        key = (kind, code)
        item = actual.setdefault(key, {'actualQty': decimal(0), 'description': row.get('material_description') or '', 'unit': row.get('unit') or ''})
        item['actualQty'] += quantity(row)
        stats = date_stats[(dates[row['source_file']], kind)]
        stats['quantity'] += quantity(row); stats['rowCount'] += 1
        if kind == 'pipe': stats['pipeCount'] += int(decimal(row.get('pipe_count')))
    expected = {}
    repo = Repository(ctx.project, ctx.user, 'WeldLibraryRow')
    if repo.table.rows.count() > 50000: raise ValidationError('预制焊口超过单次统计上限，请使用 CMS 看板')
    for row in repo.rows(limit=50001):
        for side in (1, 2):
            values = row['values']; code = values.get(f'material_code_{side}')
            if not code: continue
            mark = str(values.get(f'material_mark_{side}') or '').upper()
            kind = 'pipe' if mark == 'P' or not mark and ('pipe', code) in actual and ('other', code) not in actual else 'other'
            item = expected.setdefault((kind, code), {'expectedQty': decimal(0), 'description': values.get(f'description_{side}') or ''})
            item['expectedQty'] += decimal(values.get(f'quantity_{side}'))
    rows = []
    for (kind, code), item in expected.items():
        arrived = actual.get((kind, code), {})
        wanted = item['expectedQty']; total = arrived.get('actualQty', decimal(0)); required = min(wanted, total)
        rows.append({'materialType': kind, 'materialCode': code, 'description': arrived.get('description') or item['description'],
                     'unit': arrived.get('unit') or ('米' if kind == 'pipe' else ''), 'expectedQty': float(wanted),
                     'actualQty': float(total), 'requiredActualQty': float(required), 'extraQty': float(max(total - wanted, decimal(0))),
                     'differenceQty': float(wanted - required), 'arrivalRate': float(required / wanted * 100) if wanted else 0})
    summaries = {}
    for kind in ('pipe', 'other'):
        subset = [row for row in rows if row['materialType'] == kind]
        data = {key: sum(row[key] for row in subset) for key in ('expectedQty', 'actualQty', 'requiredActualQty', 'extraQty', 'differenceQty')}
        data.update(materialCount=len(subset), arrivalRate=data['requiredActualQty'] / data['expectedQty'] * 100 if data['expectedQty'] else 0)
        summaries[kind] = data
    return {'projectId': ctx.project.pk, 'projectName': ctx.project.project_name, 'updatedAt': timezone.now(), 'rows': rows,
            'summaries': summaries, 'dateStats': [{'date': day, 'materialType': kind, **data, 'quantity': float(data['quantity'])} for (day, kind), data in sorted(date_stats.items())]}
