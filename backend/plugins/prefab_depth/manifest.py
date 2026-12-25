from platform_core.registry import Plugin

plugin = Plugin(
    id='prefab_depth', version='1.4.0', singleton_application=True, requires=('pcf_idf',),
    dependency_versions={'pcf_idf': '>=1.5.0,<2.0.0'},
    description='基于 PCF/IDF 连接事实计算预制深度、现场口和管段。',
    default_application={'name': '预制深度', 'entry': '/prefab_depth'},
    application_permissions=('prefab_depth.view',),
    urls='plugins.prefab_depth.urls',
    job_handlers={'prefab_depth.calculate': {'handler': 'plugins.prefab_depth.workflow.execute',
        'authorize': 'plugins.prefab_depth.workflow.authorize', 'title': '预制深度计算', 'timeout': 3600, 'attempts': 1}},
    permission_rules=(('prefab_depth/', ('GET',), 'prefab_depth.view'), ('prefab_depth/', ('POST',), 'prefab_depth.run')),
    permissions={'prefab_depth.view': ('预制深度', '查看计算结果'),
                 'prefab_depth.run': ('预制深度', '执行预制深度计算')},
)
