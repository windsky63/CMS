from .data_dashboard_schema import function_tool

TABLE_TOOLS = (
    function_tool('get_business_tables', '建表前读取当前项目的表和可关联唯一键，不可猜测表ID或字段标识。', {'type': 'object', 'properties': {}, 'additionalProperties': False}),
    function_tool('design_business_table', '生成独立业务表草稿，不直接创建；至少一个必填唯一键。关联必须使用 get_business_tables 返回的目标表标识与唯一字段，类型一致。不得声称已创建。', {
        'type': 'object', 'properties': {'name': {'type': 'string'}, 'fields': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'key': {'type': 'string', 'description': '小写字母开头的英文标识'}, 'label': {'type': 'string'}, 'type': {'type': 'string', 'enum': ['text', 'number', 'date', 'boolean']}, 'required': {'type': 'boolean'}, 'unique': {'type': 'boolean'},
            'reference': {'type': 'object', 'properties': {'table': {'type': 'string'}, 'field': {'type': 'string'}}, 'required': ['table', 'field'], 'additionalProperties': False},
        }, 'required': ['key', 'label', 'type', 'required', 'unique'], 'additionalProperties': False}}}, 'required': ['name', 'fields'], 'additionalProperties': False}),
)
