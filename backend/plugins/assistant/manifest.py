from platform_core.registry import Plugin

plugin = Plugin(
    id='assistant', version='2.0.2',
    requires=('dashboard',), dependency_versions={'dashboard': '>=1.0.0,<2.0.0'},
    permissions={'form.ai': ('自建表', 'AI辅助建表'), 'assistant.use': ('助手', '使用AI助手')},
    permission_rules=(('business-tables/apply-proposal/', ('POST',), 'form.ai'),),
    urls='plugins.assistant.urls',
)
