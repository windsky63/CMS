"""Generate preview-only plans through the common task queue."""
from platform_core.role_access import permission_read
from datetime import timedelta
import hashlib
import json
import math

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils import timezone

from pipecloud.services.rbac import require_permission
from platform_core import files
from platform_core.form_access import resolve
from . import form_frames
from .models import PlanStage
from .services import Repository

OPERATIONS = {'anti-corrosion-schedule', 'cutting-schedule', 'auto-weld-schedule', 'future-schedule'}
WRITE_ROLES = ('DataSourceFile', 'WeldingPlanRow', 'AntiCorrosionMaterialOrderRow', 'MasterScheduleRow', 'PlanRecord', 'ProjectSchedulePolicy')
INPUT_ROLES = (*WRITE_ROLES, 'WeldLibraryRow', 'WeldStatusRow', 'WeldCommonData', 'WeldPreScheduleRow',
               'MaterialMatchDetailRow', 'PipeMaterialRow', 'FittingMaterialRow', 'ProjectConstraint')
ALLOWED = {'weldStartDate', 'weldDate', 'cutDate', 'commissionDate', 'commissionArea', 'targetDiameter', 'ordersPerDay', 'maxDays',
           'dateMode', 'manualWeldDates', 'skipHolidays', 'holidayDates', 'canceledWeekendDates', 'cuttingLeadDays',
           'antiCorrosionLeadDays', 'selectionMode', 'selectedLibrarySeqs'}


@permission_read()
def write_permissions(ctx):
    from platform_core.applications import require_application
    require_application(ctx.project, ctx.user, 'pipecloud')
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit'):
        require_permission(ctx.user, ctx.project, code)
    for role in WRITE_ROLES:
        resolve(ctx.project, Repository(ctx.project, ctx.user, role).table.pk, write=True)


def authorize(ctx, payload):
    write_permissions(ctx)
    if not isinstance(payload, dict) or set(payload) != {'operation', 'options'} or payload['operation'] not in OPERATIONS:
        raise ValidationError('计划生成操作无效')
    options = payload['options']
    if not isinstance(options, dict) or set(options) - ALLOWED:
        raise ValidationError('排产参数无效')
    for key in ('targetDiameter', 'commissionArea', 'ordersPerDay', 'maxDays', 'cuttingLeadDays', 'antiCorrosionLeadDays'):
        value = options.get(key)
        if value in (None, ''):
            continue
        if type(value) not in (int, float) or not math.isfinite(value) or value < (0 if key.endswith('LeadDays') else 1):
            raise ValidationError(f'{key}必须为有效正数，提前天数允许为零')
        if key in ('ordersPerDay', 'maxDays', 'cuttingLeadDays', 'antiCorrosionLeadDays') and int(value) != value:
            raise ValidationError('排产天数、单数和提前天数必须为整数')
    if options.get('dateMode', 'auto') not in ('auto', 'manual') or options.get('selectionMode', 'auto') not in ('auto', 'manual'):
        raise ValidationError('日期或选择模式无效')
    if 'skipHolidays' in options and type(options['skipHolidays']) is not bool:
        raise ValidationError('跳过节假日必须为布尔值')
    selected = options.get('selectedLibrarySeqs', [])
    if not isinstance(selected, list) or len(selected) > 50000 or any(not isinstance(item, str) or not item or len(item) > 120 for item in selected):
        raise ValidationError('手动选择的焊口标识无效')


def fingerprint(rows):
    return hashlib.sha256(json.dumps(list(rows), separators=(',', ':')).encode()).hexdigest()


def execute(job, payload):
    from . import plan_algorithms as algorithms
    authorize(job.context, payload)
    job.checkpoint(5, '读取业务表单并生成计划预览')
    with form_frames.session(job.context):
        for role in INPUT_ROLES:
            form_frames.read(role)
        options = dict(payload['options'])
        operation = payload['operation']
        kwargs = {'persist': False, **options}
        if operation == 'future-schedule':
            result = algorithms.generate_future_schedule_from_database(job.context.project, **kwargs)
        elif operation == 'anti-corrosion-schedule':
            kwargs.update(commission_area=options.get('commissionArea') or 1500,
                          selected_library_seqs=options.get('selectedLibrarySeqs'), selection_mode=options.get('selectionMode', 'auto'))
            result = algorithms.generate_anti_corrosion_schedule_from_database(job.context.project, **kwargs)
        else:
            kwargs.update(target_diameter=options.get('targetDiameter'), orders_per_day=options.get('ordersPerDay'))
            kwargs.update({'cut_date': options.get('cutDate')} if operation == 'cutting-schedule' else {'weld_date': options.get('weldDate')})
            function = algorithms.generate_cutting_schedule_from_database if operation == 'cutting-schedule' else algorithms.generate_welding_schedule_from_database
            result = function(job.context.project, **kwargs)
        outputs = result.pop('_output_files', [])
        if not outputs or len(outputs) > 120:
            raise ValidationError('没有可保存的计划，或计划文件超过 120 个，请缩小本次排产范围')
        serialized = []
        for index, output in enumerate(outputs):
            item = {key: value for key, value in output.items() if key != 'sheets'}
            item['id'] = str(index)
            item['sheets'] = {name: {'columns': list(frame.columns), 'rows': json.loads(frame.to_json(orient='records', date_format='iso'))}
                              for name, frame in output['sheets'].items()}
            serialized.append(item)
        state = form_frames.state()
        snapshots = {str(key): {'revision': revision, 'fingerprint': fingerprint(rows)} for key, (revision, rows) in state.snapshots.items()}
        bindings = {role: {'table_id': table_id, 'fields': mapping} for role, (table_id, mapping) in state.bindings.items()}
        job.checkpoint(90, '保存待确认计划，尚未写入正式计划')
        content = ContentFile(json.dumps(serialized, ensure_ascii=False, allow_nan=False).encode(), name=f'pipecloud-plan-{job.job_id}.json')
        with job.atomic():
            stored = files.generate(job.context, content, Repository(job.context.project, job.context.user, 'DataSourceFile').table.pk)
            stage = PlanStage.objects.create(project=job.context.project, actor=job.context.user, job_id=job.job_id,
                file_id=stored['id'], operation=operation, snapshots=snapshots, bindings=bindings, expires_at=timezone.now() + timedelta(hours=2))
            staged_files = [{'path': item['id'], 'name': item['file_name'], 'planKey': item['plan_key'], 'planName': item['plan_name'],
                             'planDate': item['plan_date'], 'sourceKey': item['id'], 'sheets': list(item['sheets'])} for item in serialized]
            job.complete({'ok': True, 'result': result, 'stageToken': str(stage.pk), 'stagedFiles': staged_files})
    return {}
