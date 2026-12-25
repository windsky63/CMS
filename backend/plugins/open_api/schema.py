"""OpenAPI describes the actual, deliberately small external contract."""
BASE_PATH = '/api/pipecloud/open-api/v1'


def document():
    error = {'description': '调用失败；401 不区分密钥缺失、错误、停用、撤销或过期。',
             'content': {'application/json': {'schema': {'$ref': '#/components/schemas/Error'}}}}
    responses = {str(status): error for status in (400, 401, 403, 404, 405, 429, 503)}
    responses['429'] = {**error, 'headers': {'Retry-After': {'schema': {'type': 'integer'}, 'description': '建议等待的秒数'}}}
    operations = [
        ('/applications/', 'get', 'applications', '查询密钥授权且调用账户仍可访问的应用', 'applications.read', 'Applications'),
        ('/applications/{project_id}/tables/', 'get', 'tables', '查询明确授权的表单', 'tables.read', 'Tables'),
        ('/applications/{project_id}/tables/{table_id}/', 'get', 'table', '读取授权表单结构', 'tables.read', 'TableResponse'),
        ('/applications/{project_id}/tables/{table_id}/query/', 'post', 'queryRecords', '只读查询记录；不支持聚合和关联展开', 'records.read', 'QueryResult'),
        ('/openapi.json', 'get', 'openapi', '获取本文档；需要任意有效密钥', None, None),
    ]
    paths = {}
    for path, method, name, summary, scope, response in operations:
        operation = {'operationId': name, 'summary': summary, 'responses': {
            '200': {'description': '成功', 'content': {'application/json': {'schema':
                    {'$ref': f'#/components/schemas/{response}'} if response else {'type': 'object'}}}}, **responses}}
        if scope:
            operation['description'] = f'密钥须具有 {scope}。同时校验当前调用账户角色、应用/表单范围及共享授权。'
        operation['parameters'] = [{'name': parameter, 'in': 'path', 'required': True,
                                    'schema': {'type': 'integer', 'format': 'int64', 'minimum': 1}}
                                   for parameter in ('project_id', 'table_id') if '{' + parameter + '}' in path]
        if method == 'post':
            operation['requestBody'] = {'required': True, 'content': {'application/json': {
                'schema': {'$ref': '#/components/schemas/Query'}, 'example': {'page': 1, 'page_size': 50}}}}
        paths[path] = {method: operation}
    table = {'type': 'object', 'required': ['id', 'name', 'revision', 'fields'], 'properties': {
        'id': {'type': 'integer'}, 'name': {'type': 'string'}, 'revision': {'type': 'integer'},
        'fields': {'type': 'array', 'items': {'type': 'object', 'required': ['key', 'label', 'type'], 'additionalProperties': True}}}}
    schemas = {
        'Error': {'type': 'object', 'required': ['code', 'message', 'request_id'], 'properties': {
            'code': {'type': 'string'}, 'message': {'type': 'string'}, 'request_id': {'type': 'string', 'format': 'uuid'}}},
        'Applications': {'type': 'object', 'properties': {'applications': {'type': 'array', 'items': {
            'type': 'object', 'properties': {'id': {'type': 'integer'}, 'name': {'type': 'string'}}}}}},
        'Table': table,
        'Tables': {'type': 'object', 'properties': {'tables': {'type': 'array', 'items': {'$ref': '#/components/schemas/Table'}}}},
        'TableResponse': {'type': 'object', 'properties': {'table': {'$ref': '#/components/schemas/Table'}}},
        'Filter': {'type': 'object', 'description': '空对象匹配全部；叶子为 field/op/value；组合为 all/any 数组或 not 对象。深度≤6、总节点≤100、组合项≤50、in项≤100。',
                   'properties': {'field': {'type': 'string'}, 'op': {'type': 'string', 'enum': ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in', 'contains', 'startswith', 'isnull']},
                                  'value': {}, 'all': {'type': 'array', 'items': {'$ref': '#/components/schemas/Filter'}},
                                  'any': {'type': 'array', 'items': {'$ref': '#/components/schemas/Filter'}}, 'not': {'$ref': '#/components/schemas/Filter'}}},
        'Query': {'type': 'object', 'additionalProperties': False, 'properties': {
            'page': {'type': 'integer', 'minimum': 1, 'default': 1},
            'page_size': {'type': 'integer', 'minimum': 1, 'maximum': 500, 'default': 50},
            'fields': {'type': 'array', 'uniqueItems': True, 'items': {'type': 'string'}},
            'filter': {'$ref': '#/components/schemas/Filter'},
            'sort': {'type': 'array', 'maxItems': 5, 'items': {'type': 'object', 'required': ['field'], 'additionalProperties': False,
                     'properties': {'field': {'type': 'string'}, 'direction': {'type': 'string', 'enum': ['asc', 'desc'], 'default': 'asc'}}}},
            'cursor': {'type': 'string', 'description': '首次传 start，此后传 next_cursor；保持其他参数相同，不支持自定义排序；有效期1小时。'}}},
        'QueryResult': {'type': 'object', 'properties': {
            'table': {'$ref': '#/components/schemas/Table'}, 'total': {'type': ['integer', 'null']},
            'page': {'type': 'integer'}, 'page_size': {'type': 'integer'}, 'totalPages': {'type': ['integer', 'null']},
            'has_more': {'type': 'boolean'}, 'next_cursor': {'type': ['string', 'null']},
            'rows': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'id': {'type': 'integer'}, 'revision': {'type': 'integer'}, 'state': {'type': 'string'},
                'values': {'type': 'object', 'additionalProperties': True}}}}}},
    }
    return {'openapi': '3.1.0', 'info': {'title': 'CMS 开放接口', 'version': '1.0.0',
            'description': '后台管理取得永久/临时密钥后，通过 Authorization: Bearer 调用。仅开放已授权表单的只读接口。所有请求拒绝 URL 查询参数。'},
            'servers': [{'url': BASE_PATH}], 'security': [{'APIKey': []}], 'paths': paths,
            'components': {'securitySchemes': {'APIKey': {'type': 'http', 'scheme': 'bearer', 'bearerFormat': 'CMS API Key'}}, 'schemas': schemas}}

