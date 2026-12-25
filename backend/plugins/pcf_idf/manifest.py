from platform_core.registry import Plugin

plugin = Plugin(
    id='pcf_idf', version='1.5.0', singleton_application=True,
    default_application={'name':'PCF/IDF 解析','entry':'/pcf_idf'},
    application_permissions=('pcf_idf.view',),
    urls='plugins.pcf_idf.urls',
    job_handlers={'pcf_idf.parse': {'handler': 'plugins.pcf_idf.workflow.execute',
        'authorize': 'plugins.pcf_idf.workflow.authorize', 'title': 'PCF/IDF 解析', 'timeout': 3600, 'attempts': 1}},
    permission_rules=(('pcf_idf/', ('GET',), 'pcf_idf.view'), ('pcf_idf/', ('POST',), 'pcf_idf.run')),
    description='共享 PCF/IDF 元件、材料、焊口和连接事实解析。',
    permissions={'pcf_idf.view': ('设计文件解析', '查看解析结果'),
                 'pcf_idf.run': ('设计文件解析', '解析设计文件')},
)
