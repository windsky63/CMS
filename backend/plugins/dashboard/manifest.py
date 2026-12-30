from platform_core.registry import Plugin

plugin = Plugin(id='dashboard', version='1.11.2', permissions={'dashboard.view': ('看板', '查看看板'), 'dashboard.edit': ('看板', '编辑图表与布局'), 'dashboard.pages': ('看板', '管理看板页面'), 'dashboard.restore': ('看板', '恢复看板版本')}, menu_node_handlers={'dashboard': {'permission': 'dashboard.edit', 'delete': 'plugins.dashboard.services.boards.delete_page'}}, urls="plugins.dashboard.urls",
    job_handlers={'dashboard.export': {'handler':'plugins.dashboard.exports.execute',
        'authorize':'plugins.dashboard.exports.authorize','title':'导出看板数据','timeout':600,'attempts':2}},
    ai_tools={
    'dashboard_read_metrics': {'description':'读取当前应用配置看板和真实统计结果','parameters':{'type':'object','properties':{},'additionalProperties':False},'mode':'read','authorize':'plugins.dashboard.tools.authorize_read','handler':'plugins.dashboard.tools.read'},
    'dashboard_plan_page': {'description':'生成新看板页面及组件的待确认计划；保留已有菜单和组件。page_id 使用不超过24字符的英文小写字母/数字/短横线。组件支持普通指标、kind=text 的文本（content/style/width/height），kind=extension 的注册业务组件。不会自动执行。','parameters':{'type':'object','properties':{'page_id':{'type':'string'},'name':{'type':'string'},'widgets':{'type':'array','items':{'type':'object'},'maxItems':20}},'required':['page_id','name','widgets'],'additionalProperties':False},'mode':'write','authorize':'plugins.dashboard.tools.authorize_page','prepare':'plugins.dashboard.tools.prepare_page','handler':'plugins.dashboard.tools.write_page'},
    'dashboard_plan_metrics': {'description':'生成当前应用看板组件配置的替换计划；提供 widgets，每项包括 id、title、table_id、query（metrics/group_by/filter/related_group）、chart。用户确认后才保存。','parameters':{'type':'object','properties':{'widgets':{'type':'array','items':{'type':'object'},'maxItems':20}},'required':['widgets'],'additionalProperties':False},'mode':'write','authorize':'plugins.dashboard.tools.authorize_write','prepare':'plugins.dashboard.tools.prepare','handler':'plugins.dashboard.tools.write'}
})
