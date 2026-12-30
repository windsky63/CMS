"""Public task and request adapters for original material matching workflows."""
from platform_core.role_access import permission_read
import json
from django.core.exceptions import ValidationError
from pipecloud.services.rbac import require_permission
from platform_core.form_access import resolve
from .services import Repository
from . import form_frames


@permission_read()
def authorize(ctx, payload):
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    allowed = {'onlyAutoWeld', 'selectionMode', 'selectedLibrarySeqs', 'preserveMatchedResults', 'concentrationDimension', 'concentrationThresholdPercent'}
    if not isinstance(payload, dict) or set(payload) - allowed: raise ValidationError('材料匹配参数无效')
    for key in ('onlyAutoWeld', 'preserveMatchedResults'):
        if key in payload and type(payload[key]) is not bool: raise ValidationError(f'{key} 必须是布尔值')
    if payload.get('selectionMode', 'auto') not in ('auto', 'manual'): raise ValidationError('材料选择方式无效')
    if payload.get('concentrationDimension', 'segment') not in ('segment', 'weld'): raise ValidationError('集中度维度无效')
    number = payload.get('concentrationThresholdPercent', 50)
    if type(number) not in (int, float) or not 0 <= number <= 100: raise ValidationError('集中度必须介于 0 至 100')
    selected = payload.get('selectedLibrarySeqs', [])
    if not isinstance(selected, list) or len(selected) > 5000 or any(not isinstance(key, (str, int)) or isinstance(key, bool) or not str(key).strip() for key in selected):
        raise ValidationError('选中的焊口标识无效或过多')
    if payload.get('selectionMode') == 'manual' and not selected: raise ValidationError('手动匹配需要选择焊口')
    for role in form_frames.WRITE_ROLES:
        target = Repository(ctx.project, ctx.user, role)
        resolve(ctx.project, target.table.pk, write=True)


def execute(job, payload):
    from .material_algorithms import match_and_lock_materials_from_database
    job.checkpoint(5, '读取焊口、材料和已有占用')
    authorize(job.context, payload)
    with form_frames.session(job.context, job=job, action='material_lock'):
        result = match_and_lock_materials_from_database(job.context.project,
            only_auto_weld=payload.get('onlyAutoWeld', False), selection_mode=payload.get('selectionMode', 'auto'),
            selected_library_seqs=payload.get('selectedLibrarySeqs'), preserve_matched_results=payload.get('preserveMatchedResults', False),
            concentration_dimension=payload.get('concentrationDimension', 'segment'),
            concentration_threshold_percent=payload.get('concentrationThresholdPercent', 50))
        job.complete(result)
    return {}


def release(ctx, payload):
    from .material_algorithms import release_material_locks_from_database
    if not isinstance(payload, dict) or set(payload) != {'selectedLibrarySeqs'}: raise ValidationError('释放参数无效')
    authorize(ctx, {'selectionMode': 'manual', **payload})
    with form_frames.session(ctx, action='material_release'):
        return release_material_locks_from_database(ctx.project, payload['selectedLibrarySeqs'])


def query(ctx, sheet=None):
    sheets = ['预排产匹配结果', '材料匹配明细']
    sheet = sheet or sheets[0]
    if sheet not in sheets: raise ValidationError('匹配结果工作表不存在')
    with form_frames.session(ctx):
        role = 'MaterialMatchDetailRow' if sheet == sheets[1] else 'WeldPreScheduleRow'
        frame, source, _ = form_frames._source_dataframe(ctx.project, 'pre-schedule', 'material-locking', role, sheet_name=sheet)
        return {'sheet': sheet, 'sheets': sheets, 'path': f'erp://apps/{ctx.project.pk}/material-locking',
                'columns': list(frame.columns), 'rows': json.loads(frame.to_json(orient='records')), 'total': len(frame)}
