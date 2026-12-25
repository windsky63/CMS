from platform_core.registry import Plugin


plugin = Plugin(
    id='open_api', version='1.0.1',
    description='使用永久或临时密钥，向外部系统开放明确授权的只读表单数据。',
    django_app='plugins.open_api.apps.OpenAPIConfig',
    urls='plugins.open_api.urls',
)

