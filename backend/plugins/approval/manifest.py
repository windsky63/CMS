from platform_core.registry import Plugin

plugin = Plugin(id='approval', version='1.5.6', permissions={'workflow.design': ('流程', '设计与发布流程'), 'workflow.start': ('流程', '发起审批'), 'workflow.manage': ('流程', '查看应用全部流程')}, urls="plugins.approval.urls")
