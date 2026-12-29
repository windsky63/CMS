"""Reference lookup fields evaluated by the server on every write."""
from django.core.exceptions import ValidationError


def validate(project,fields):
    from pipecloud.services.business_tables import target_descriptor
    known={field['key']:field for field in fields}
    for field in fields:
        config=field.get('lookup')
        if not config:continue
        if not isinstance(config,dict) or set(config)-{'source','field','live'} or type(config.get('live',False)) is not bool or not isinstance(config.get('source'),str) or not isinstance(config.get('field'),str):raise ValidationError('联动字段配置无效')
        source=known.get(config['source'])
        if not source or not source.get('reference') or source['key']==field['key'] or field.get('reference') or field.get('unique') or field['type'] in {'attachment','member','json','dictionary'}:raise ValidationError('联动来源须为关联字段，目标须为普通标量字段')
        target=target_descriptor(project,source['reference']['table'])
        if config.get('live') and 'table' not in target:
            raise ValidationError('实时展示需要业务表单')
        remote=next((item for item in target['fields'] if item['key']==config['field']),None)
        if not remote or remote['type']!=field['type'] or remote.get('lookup'):raise ValidationError('联动来源类型不匹配或包含间接联动')
        if field['type']=='enum' and remote.get('options')!=field.get('options'):raise ValidationError('联动枚举选项须保持一致')


def prepare(project,table,values):
    from pipecloud.services.business_tables import resolve_reference
    known={field['key']:field for field in table.fields};cache={}
    for field in table.fields:
        config=field.get('lookup')
        if not config:continue
        source=known[config['source']];value=values.get(source['key'])
        if value is None:values[field['key']]=None;continue
        if source['key'] not in cache:cache[source['key']]=resolve_reference(project,source['reference'],value)
        target,row=cache[source['key']]
        if config['field'] not in {item['key'] for item in target['fields']}:raise ValidationError('联动来源字段已变化')
        values[field['key']]=row.values.get(config['field']) if 'table' in target else getattr(row,config['field'])
    return values
