# 通用通知

通知插件公开 `plugins.notifications.api.notify(project, recipients, key=..., title=..., resource=...)`，允许其他插件通过声明依赖调用。资源只接受 application、record（需 table_id）、approval、job 及有效 ID，不允许任意 URL。也可在事务中发布 `notification.requested`，参数为 project_id、user_ids、key、title、resource，通过现有持久事件投递。

通知按用户与 key 幂等。相同 key 不同内容拒绝，最多 500 接收人。发送前检查用户和资源权限，收件箱读取时再次检查；权限撤销后隐藏相应消息。消息“查看”链接由平台生成，目标接口继续校验身份、应用和资源范围。业务记录链接进入相应应用表单，任务链接进入后台管理并打开任务详情，流程链接定位应用及实例。

任务 succeeded、failed、cancelled 事件自动生成通知，发送给提交用户。重试按新任务 ID 分别通知。任务结果仍从文件中心授权下载。审批原通知继续兼容，历史 instance_id 保留，新资源字段不要求历史数据转换。

升级执行 migrate，新增 erp_notifications.0002；通知插件前后端版本同步为 1.1.0。运行中的事件、任务进程须重启以加载新订阅。通知停用期间，已有投递保留，恢复后可继续处理。通知目前仍声明审批依赖，既有插件组合兼容。

验证：通知与导入相关 MySQL 测试覆盖事件幂等、跨用户隔离、资源链接、权限撤销、任务通知及错误报告授权下载。真实浏览器完整链路已从首页超时通知的“查看”进入相应应用和审批实例，完成同意与状态写回；通知事件、资源授权和页面API均未模拟。入口 `platform_core.test_integration_browser`。
