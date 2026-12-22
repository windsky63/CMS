# 可配置指标看板

看板插件版本 1.2.0，保留原业务表概览，并提供指标组件、分组统计、等值筛选、条形对比、明细与历史恢复。复用 PluginConfiguration/ConfigurationAudit，不新增模型迁移或独立查询引擎。

每个应用最多 20 个组件。组件包括稳定 id、title、table_id、chart（table/bar）和公共查询 query（filter/group_by/metrics）。后端契约支持公共查询已有筛选树、最多三个分组和多个指标，简洁界面先提供一个指标、一个分组和一个等值筛选；统计包括计数、求和、平均、最小和最大。整数、金额按数值计算，JSON 和附件沿用公共查询限制。

保存需 dashboard.edit，查看需 dashboard.view；每次保存、读取、查看明细仍执行 DataContext 的 form.view 和表单归属/共享检查。撤销表单权限或共享后组件不能继续返回数据。明细只允许提交组件定义的分组键，并始终和原筛选组合，禁止拿明细请求扩大原组件的数据范围。明细每页 50 条。

保存使用 revision 防止覆盖别人配置。每次保存写审计历史；恢复需 dashboard.edit 和 dashboard.restore，从同应用、同配置历史读取并重新验证当前权限、字段和共享范围，再创建新版本，不删除现有历史。历史接口最近 50 版。所有接口执行后端验证，不依赖隐藏按钮。

路径 `/api/pipecloud/projects/<id>/data-dashboard/board/`：GET 配置及实际统计结果，PUT `{revision,widgets}` 保存；POST `drill/` 使用 widget_id/group/page；GET `history/` 获取历史，POST `{revision,audit_id}` 恢复。公开跨插件契约为 dashboard.api.read_board/save_board/query_board/drill_board。

现支持 `related_group: {source: "本表关联字段", field: "目标表维度", name: "结果维度名"}`。可沿一跳 CMS 关联字段取目标表标量维度，对本表指标分组；可同时追加最多两个本表维度。使用 MySQL 相关子查询，不把记录拉到 Python 进行无界拼接；每条来源记录只计一次。未关联或无有效目标记录归入空值组。来源表、目标表分别校验应用与共享权限，撤销目标共享后不能继续执行。维度最多 1000 组，超过时要求缩小筛选。钻取复用同一关联表达式和原始筛选，再交给普通公共记录查询分页与附件展示。仅支持一跳维度、来源表指标，不支持任意多表 SQL 或多跳连接。

五项独立 MySQL 测试覆盖金额求和、普通/关联分组、原筛选与空值组明细、版本恢复和冲突、权限撤销和 HTTP 检查。真实浏览器已在独立 MySQL/Django 下完成普通指标和关联维度两项配置→明细→删除→恢复，包含选择来源表单、关联字段和目标区域维度，核对配置版本为3；未模拟接口。执行 `plugins.dashboard.test_browser`。另在完整链路中验证审批写回后由AI工具准备计划、用户确认创建统计、打开实际记录明细；仅外部模型响应源受控，真实工具与看板服务未模拟。
