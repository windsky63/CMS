"""Explicit, read-only adapters from CMS forms to copied PipeCloud dataframe algorithms."""
import json
from django.core.exceptions import ValidationError
from pipecloud.services.rbac import require_permission
from .services import Repository, role_spec

OPERATIONS = {
    'weld-library': {'name': '合并焊口库', 'inputs': ['手工焊来源', '自动焊来源']},
    'pipe-library': {'name': '生成管子材料库', 'inputs': ['到货材料']},
    'fitting-library': {'name': '生成管件法兰材料库', 'inputs': ['到货材料']},
    'welding-orders': {'name': '焊接排产抽取', 'inputs': ['待排产焊口']},
    'anti-corrosion': {'name': '防腐委托汇总', 'inputs': ['管子材料库', '管件法兰材料库']},
}


def calculate(project, actor, body):
    import pandas as pd
    require_permission(actor, project, 'pipecloud.run')
    operation = body.get('operation')
    roles = body.get('inputs')
    if operation not in OPERATIONS or not isinstance(roles, list) or len(roles) != len(OPERATIONS[operation]['inputs']):
        raise ValidationError('计算操作或输入表单数量无效')
    frames = []
    for role in roles:
        if not isinstance(role, str):
            raise ValidationError('输入业务角色无效')
        repo = Repository(project, actor, role)
        if repo.table.rows.count() > 5000:
            raise ValidationError('当前同步预览最多接受每个输入表单 5000 条记录')
        labels = {f['key']: f['label'] for f in role_spec(role)['fields']}
        records = repo.rows(limit=5001)
        frames.append(pd.DataFrame([{labels[key]: value for key, value in row['values'].items()} for row in records], columns=list(labels.values())))
    try:
        if operation == 'weld-library':
            from .algorithms.initialization.weld_library_maintenance import build_unified_weld_library
            result = build_unified_weld_library(*frames)
        elif operation in ('pipe-library', 'fitting-library'):
            from .algorithms.arrival.material_library_maintenance import build_pipe_material_library, build_fitting_flange_material_library, PIPE_COUNT_COL
            for column in ('来源入库单文件', '入库日期'):
                if column not in frames[0]:
                    frames[0][column] = ''
            if operation == 'pipe-library' and PIPE_COUNT_COL in frames[0]:
                count = pd.to_numeric(frames[0][PIPE_COUNT_COL], errors='coerce').fillna(1).clip(lower=1)
                if count.sum() > 10000:
                    raise ValidationError('展开后的管子记录超过 10000 条，请分批处理')
            result = (build_pipe_material_library if operation == 'pipe-library' else build_fitting_flange_material_library)(frames[0])
        elif operation == 'welding-orders':
            from .algorithms.welding.auto_weld_schedule.extract_welds import extract_welds_multiple_times
            diameter = float(body.get('target_diameter', 780))
            orders = body.get('orders', 1)
            if not 0 < diameter <= 1000000 or type(orders) is not int or not 1 <= orders <= 100:
                raise ValidationError('排产目标寸径或单数无效')
            batches = extract_welds_multiple_times(frames[0], num_extractions=orders, target_diameter=diameter)
            result = pd.concat([batch['data'] for batch in batches], ignore_index=True) if batches else pd.DataFrame()
        else:
            from .algorithms.anti_corrosion.main import build_anti_corrosion_commission_summary
            result = build_anti_corrosion_commission_summary(*frames)
    except (KeyError, ValueError, TypeError, AttributeError) as exc:
        raise ValidationError(f'业务计算未通过，请检查输入表单字段与数据：{exc}') from exc
    if len(result) > 10000:
        raise ValidationError('结果超过 10000 条，请缩小输入范围')
    # JSON serialization converts numpy values and NaN into portable JSON scalars/null.
    return {'columns': list(result.columns), 'rows': json.loads(result.to_json(orient='records', date_format='iso')),
            'operation': operation, 'preview_only': True}
