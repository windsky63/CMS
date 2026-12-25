from platform_core.tooling import function_tool

TABLE_TOOLS = (
    function_tool('get_business_tables', '读取当前用户有权访问的表单目录；指定 table_id 读取该表完整字段、唯一键和关联，搭建表单或看板前先使用，不可猜测编号或字段。', {'type': 'object', 'properties': {'table_id':{'type':'integer'},'search':{'type':'string'}}, 'additionalProperties': False}),
    function_tool('design_business_table', '生成独立业务表草稿，不直接创建；至少一个必填唯一键。关联必须使用 get_business_tables 返回的目标表标识与唯一字段，类型一致。不得声称已创建。', {
        'type': 'object', 'properties': {'name': {'type': 'string'}, 'fields': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'key': {'type': 'string', 'description': '小写字母开头的英文标识'}, 'label': {'type': 'string'}, 'type': {'type': 'string', 'enum': ['text', 'number', 'integer', 'money', 'date', 'datetime', 'boolean', 'enum', 'json', 'attachment']}, 'required': {'type': 'boolean'}, 'unique': {'type': 'boolean'},
            'options': {'type':'array','items':{'type':'string'},'maxItems':100,'description':'枚举类型必需的稳定选项值'},
            'reference': {'type': 'object', 'properties': {'table': {'type': 'string'}, 'field': {'type': 'string'}}, 'required': ['table', 'field'], 'additionalProperties': False},
        }, 'required': ['key', 'label', 'type', 'required', 'unique'], 'additionalProperties': False}}}, 'required': ['name', 'fields'], 'additionalProperties': False}),
)
