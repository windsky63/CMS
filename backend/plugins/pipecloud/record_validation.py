"""Keep owned PipeCloud form invariants in every write path, including ordinary CMS editing."""
from django.core.exceptions import ValidationError
from .models import FormBinding
from .services import role_spec,check_table,retired_specs


def private_forms():
    return FormBinding.objects.values_list('table_id', flat=True)


def validate(context,table,values,previous,row,operation):
    from .write_preparation import for_table
    for binding in for_table(table):
        if binding.role in retired_specs():
            raise ValidationError('记录管理表已停用，请先备份并清理历史表单')
        identity = binding.fields['record_key']
        protected_key = str(previous.get(identity) or values.get(identity) or '')
        if binding.role in ('WeldStatusRow', 'WeldLibraryRow', 'MasterScheduleRow') and context.source not in (
                'pipecloud', 'pipecloud.execution', 'pipecloud.compute', 'pipecloud.plan', 'pipecloud.rollover', 'pipecloud.maintenance'):
            statuses = ('material_arrival_status', 'material_anti_corrosion_status', 'material_cutting_status', 'completed_flag')
            for status in statuses:
                key = binding.fields.get(status)
                if key and values.get(key) != previous.get(key) and (values.get(key) not in (None, False) or previous.get(key) is True):
                    raise ValidationError('施工状态由对应业务操作同步，不能通过普通表单修改完成情况')
            if operation == 'delete' or (row and any(values.get(binding.fields.get(key)) != previous.get(binding.fields.get(key)) for key in ('record_key', 'library_seq'))):
                raise ValidationError('业务状态关联记录不能直接删除或更换标识')
        if binding.role in ('PlanRecord', 'WeldingPlanRow', 'AntiCorrosionMaterialOrderRow') and context.source not in (
                'pipecloud.plan', 'pipecloud.compute', 'pipecloud.execution', 'pipecloud.rollover', 'pipecloud.maintenance'):
            raise ValidationError('正式计划须通过 PipeCloud 计划页面维护，以同步工序状态和库存；不能直接编辑计划表单')
        if binding.role == 'MaterialStockMovement' and (operation == 'delete' or context.source != 'pipecloud.inventory'):
            raise ValidationError('库存流水只允许业务入库、撤销和排产操作追加，不能直接编辑或删除')
        if binding.role in ('ArrivalMaterialRow', 'ArrivalOrderRow', 'DataSourceFile') and protected_key.startswith('arrival:') and context.source not in ('pipecloud.arrival', 'pipecloud.inventory'):
            raise ValidationError('已入库的到货记录不能直接修改或删除，请先撤销到货单')
        if binding.role in ('PipeMaterialRow', 'FittingMaterialRow') and protected_key.startswith('stock:') and context.source != 'pipecloud.inventory':
            raise ValidationError('业务库存只能通过入库、撤销和材料占用操作调整')
        if binding.role == 'DataSourceFile' and protected_key.startswith('stock-source:') and context.source != 'pipecloud.inventory':
            raise ValidationError('库存来源信息不能直接修改或删除')
        if binding.role == 'DataSourceFile' and protected_key.startswith('computed:') and context.source != 'pipecloud.compute':
            raise ValidationError('计算结果来源信息不能直接修改或删除')
        if operation == 'delete':
            continue
        mapping={'table_id':table.pk,'fields':binding.fields}
        check_table(binding.workspace.project,binding.role,mapping)
        spec=role_spec(binding.role)
        for field in spec['fields']:
            key=binding.fields[field['key']]
            value=values.get(key)
            meta=spec['metadata'].get(field['key'],{})
            if value is None:continue
            if meta.get('max_length') and len(str(value))>meta['max_length']:
                raise ValidationError(f'{field["label"]}最多 {meta["max_length"]} 个字符')
            # Native types and any persisted legacy controls have already been validated by CMS.
            if meta.get('source_type') in ('PositiveIntegerField', 'PositiveSmallIntegerField') and int(value) < 0:
                raise ValidationError(f'{field["label"]}只接受非负整数')


# This hook validates values and locked configuration, not prior records in a batch.
validate.batch_safe = True
from .write_preparation import prepare_hook_tables
validate.prepare_tables = prepare_hook_tables
