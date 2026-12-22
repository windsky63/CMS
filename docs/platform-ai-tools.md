# 插件 AI 工具与操作计划

Plugin.ai_tools 是可信插件的工具注册契约。名称须为 `<plugin_id>_<name>`，声明 description、parameters、mode、authorize、handler；write 还需 prepare。回调路径必须属于自身插件，预检检查可调用性。parameters 是给模型的 JSON Schema 提示，不能替代后端 authorize 的参数与权限校验。所有工具调用复用实际 Context(user,project)，要求 assistant.use；具体资源权限仍由各工具服务校验。

read 工具直接返回真实服务结果。write 工具在模型调用时只运行 prepare，并在 ToolPlan 中记录参数、基线、用户/应用、插件代码版本与契约指纹，返回可审阅计划。模型工具列表里没有确认工具；仅用户界面通过 CSRF 保护的 POST `/api/pipecloud/platform/ai/plans/<id>/confirm/?project_id=...` 确认。

确认时锁计划行，验证用户和应用、30 分钟有效期、插件启用/版本、实时权限，再重新运行 prepare 比较基线；变化则拒绝执行。handler、计划成功状态与结果在同一事务中提交。重复确认已执行计划返回原结果，不重复写入。插件不能在 prepare/authorize 内产生外部副作用；原子性只覆盖数据库事务，外部系统操作须自行保证幂等。参数、基线与结果限制为 64 KiB JSON 对象，大内容用文件服务。

看板提供两个真实工具：dashboard_read_metrics 读取配置及统计；dashboard_plan_metrics 接收 widgets，生成替换看板配置的计划，记录看板版本、涉及来源/关联表的结构版本与预览组件，用户确认才通过公共看板服务保存。确认重新校验所有表单和共享权限。旧返回“尚未接入”的看板工具不再向模型声明，原建表草稿接口保留兼容。

助手插件版本 1.2.1，action_plan SSE 事件驱动预览和确认按钮。新增 erp_platform.0015 持久计划模型，升级需 migrate 并重启进程。Header的AI按钮从右侧打开同一个助手组件，并传递应用及页面上下文；教程独立放在业务应用Header，由插件注册内容，详情见[平台易用性](platform-usability.md)。取消界面计划只移除本地卡片，不执行任何写入；服务端计划仍会自然过期。

6 项独立 MySQL 测试验证真实看板读取、模型只准备计划、事务执行及重复确认、归属隔离、过期、插件指纹变化、配置变化、权限撤销、HTTP 入口及模型 SSE 工具调用循环。前端 7 项契约与构建、迁移漂移和插件边界通过。`platform_core.test_integration_browser` 已连接真实 Django/MySQL，验证 action_plan 流式事件显示、用户点击确认和实际看板配置写入；仅模型响应源使用受控替身。真实外部模型调用仍未验收，不能把受控模型响应当作外部服务可用证明。
