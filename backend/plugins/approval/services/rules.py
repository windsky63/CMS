"""Bounded conditional routing and transactional business writeback."""
from decimal import Decimal
from django.core.exceptions import ValidationError
from pipecloud.services.business_tables import normalize
from pipecloud.services.rbac import require_permission
from platform_core.record_rules import COMPARISONS


def validate(table,node,actor=None):
    result={};fields={field['key']:field for field in table.fields}
    condition=node.get('when')
    if condition:
        if not isinstance(condition,dict) or set(condition)!={'field','op','value'} or condition.get('field') not in fields or condition.get('op') not in COMPARISONS:raise ValidationError('节点条件无效')
        field=fields[condition['field']]
        if field['type'] in {'json','attachment'}:raise ValidationError('结构字段不能作为审批条件')
        result['when']={**condition,'value':normalize(dict(field,required=False),condition['value'])}
    hours=node.get('timeout_hours')
    if hours is not None:
        if type(hours)is not int or not 1<=hours<=8760:raise ValidationError('节点超时须为 1 至 8760 小时')
        result['timeout_hours']=hours
    key=node.get('supplement')
    if key and node['kind']=='approval':
        field=fields.get(key)
        from platform_core.record_rules import behavior
        config=behavior(table)
        if (not field or field['type']!='text' or any(field.get(k) for k in ('reference','lookup','control','serial','unique'))
                or config and key in config.formulas or key in (node.get('writeback') or {})
                or node['mode']=='all' and len(node['users'])>1):
            raise ValidationError('补充资料请选择单人审批或或签节点的普通文本字段')
        result['supplement']=key
    updates=node.get('writeback')
    if updates:
        if not isinstance(updates,dict) or len(updates)>20 or set(updates)-fields.keys():raise ValidationError('审批写回字段无效')
        if node['kind']!='approval':raise ValidationError('只有审批节点可配置写回')
        if any(fields[key].get('lookup') or fields[key].get('reference') or fields[key]['type'] in {'attachment','member'} for key in updates):raise ValidationError('写回仅支持非关联、非人员和非附件字段')
        result['writeback']={key:normalize(fields[key],value) for key,value in updates.items()}
        if actor:
            require_permission(actor,table.project,'form.record.edit')
            result['writeback_actor']=actor.pk
        else:result['writeback_actor']=node.get('writeback_actor')
        if type(result['writeback_actor'])is not int:raise ValidationError('写回缺少流程发布者身份，请重新发布')
    return result


def matches(node,snapshot):
    condition=node.get('when')
    if not condition:return True
    left=snapshot['values'].get(condition['field']);right=condition['value']
    if left is None or right is None:return COMPARISONS[condition['op']](left,right) if condition['op'] in {'eq','ne'} else False
    field=next(field for field in snapshot['fields'] if field['key']==condition['field'])
    if field['type'] in {'number','money','integer'}:left,right=Decimal(str(left)),Decimal(str(right))
    return COMPARISONS[condition['op']](left,right)


def writeback(instance,node):
    if not node.get('writeback'):return
    from django.contrib.auth import get_user_model
    from pipecloud.services.business_tables import save_row
    from platform_core.record_context import mutation
    actor=get_user_model().objects.get(pk=node['writeback_actor'],is_active=True)
    row=instance.row;row.refresh_from_db()
    require_permission(actor,row.table.project,'form.record.edit')
    with mutation(actor,row.table.project,source='approval',action='approval_writeback',workflow_rows=[row.pk]):
        save_row(row.table.project,row.table_id,{'schemaRevision':row.table.revision,'revision':row.revision,'values':{**row.values,**node['writeback']}},row.pk)


def supplement(instance,node,user,body):
    from pipecloud.services.business_tables import save_row
    from platform_core.record_context import mutation
    from platform_core.role_access import require
    row=instance.row
    table=row.table
    require(user,table.project,'form.record.edit',table)
    text=body.get('supplement')
    if not isinstance(text,str) or not text.strip():
        raise ValidationError('请填写节点补充资料')
    validate(table, node)
    with mutation(user,table.project,source='approval',action='approval_supplement',workflow_rows=[row.pk]):
        save_row(table.project,table.pk,{'schemaRevision':body.get('schema_revision'),
            'revision':body.get('row_revision'),'values':{**row.values,node['supplement']:text.strip()}},row.pk)
