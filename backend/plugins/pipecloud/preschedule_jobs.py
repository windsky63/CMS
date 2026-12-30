"""CMS task integration for the original coating, cutting and welding pre-schedules."""
from platform_core.role_access import permission_read
import json
from django.core.exceptions import ValidationError
from pipecloud.services.rbac import require_permission
from platform_core.form_access import resolve
from .services import Repository
from . import form_frames

OPERATIONS = {'anti-corrosion-pre-schedule': 'anti-corrosion-pre-schedule',
              'weld-pre-schedule': 'weld-pre-schedule', 'welding-pre-schedule': 'welding-pre-schedule'}
WRITE_ROLES = ('DataSourceFile', 'WeldPreScheduleRow')


@permission_read()
def authorize(ctx, payload):
    for code in ('pipecloud.run', 'project.view', 'form.view', 'form.record.create', 'form.record.edit', 'form.record.delete'):
        require_permission(ctx.user, ctx.project, code)
    if not isinstance(payload, dict) or set(payload) != {'operation', 'options'} or payload['operation'] not in OPERATIONS:
        raise ValidationError('预排产操作无效')
    options = payload['options']
    allowed = {'onlyAutoWeld', 'ignoreAntiCorrosionStatus', 'concentrationDimension', 'concentrationThresholdPercent'}
    if not isinstance(options, dict) or set(options) - allowed: raise ValidationError('预排产参数无效')
    for key in ('onlyAutoWeld', 'ignoreAntiCorrosionStatus'):
        if key in options and type(options[key]) is not bool: raise ValidationError('预排产开关必须是布尔值')
    if options.get('concentrationDimension', 'segment') not in ('segment', 'weld'): raise ValidationError('集中度维度无效')
    number = options.get('concentrationThresholdPercent', 50)
    if type(number) not in (int, float) or not 0 <= number <= 100: raise ValidationError('集中度必须介于 0 至 100')
    for role in WRITE_ROLES:
        repo = Repository(ctx.project, ctx.user, role)
        resolve(ctx.project, repo.table.pk, write=True)


def project_process_sequence(project):
    form_frames.ensure_project_tables(project)
    for row in form_frames.read('ProjectConstraint'):
        values = row['values']
        if values.get('rule_key') == 'coating_welding_sequence' and values.get('enabled'):
            sequence = (values.get('parameters') or {}).get('sequence')
            if sequence in ('coating_before_welding', 'welding_before_coating', 'no_fixed_order'): return sequence
    return 'coating_before_welding'


def _planned_library_seqs(project, planned_field, missing_field=None):
    form_frames.ensure_project_tables(project)
    return {row['values']['library_seq'] for row in form_frames.read('MasterScheduleRow')
            if row['values'].get(planned_field) and (not missing_field or not row['values'].get(missing_field))}


def execute(job, payload):
    from . import preschedule_algorithms as algorithms
    job.checkpoint(5, '读取业务表单并计算预排产')
    authorize(job.context, payload)
    options = payload['options']; operation = payload['operation']
    with form_frames.session(job.context, job=job, action=operation, write_roles=WRITE_ROLES):
        if operation == 'welding-pre-schedule':
            result = algorithms.match_welding_pre_schedule_from_database(job.context.project)
        else:
            function = algorithms.match_anti_corrosion_pre_schedule_from_database if operation == 'anti-corrosion-pre-schedule' else algorithms.match_weld_pre_schedule_from_database
            arguments = {'only_auto_weld': options.get('onlyAutoWeld', False),
                         'concentration_dimension': options.get('concentrationDimension', 'segment'),
                         'concentration_threshold_percent': options.get('concentrationThresholdPercent', 50)}
            if operation == 'weld-pre-schedule': arguments['ignore_anti_corrosion_status'] = options.get('ignoreAntiCorrosionStatus', False)
            result = function(job.context.project, **arguments)
        job.complete(result)
    return {}


def query(ctx, operation, sheet=None):
    if operation not in OPERATIONS: raise ValidationError('预排产类型不存在')
    with form_frames.session(ctx):
        frame, source, selected = form_frames._source_dataframe(ctx.project, 'pre-schedule', operation, 'WeldPreScheduleRow', sheet_name=sheet)
        if source:
            all_rows = [row for row in form_frames.read('WeldPreScheduleRow') if row['values'].get('source_file') == source.record_key]
            sheets = list(dict.fromkeys(row['values'].get('sheet_name') for row in all_rows))
        else:
            sheets = []
        if sheet and sheets and sheet not in sheets: raise ValidationError('预排产工作表不存在')
        return {'sheet': selected or sheet or '预排产匹配结果', 'sheets': sheets or ['预排产匹配结果'],
                'path': f'erp://apps/{ctx.project.pk}/{operation}', 'columns': list(frame.columns),
                'rows': json.loads(frame.to_json(orient='records')), 'total': len(frame)}
