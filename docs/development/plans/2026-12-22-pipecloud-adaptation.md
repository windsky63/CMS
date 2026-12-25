# PipeCloud Adaptation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** 在已有应用中按需启用 PipeCloud、按功能分组业务表单，并接通计划、执行、模型与导出流程。

**Architecture:** 公共平台保存应用插件关联与初始化版本，PipeCloud 负责自己的表单菜单、业务状态及算法。沿用 CMS 表单仓储、文件中心、MySQL 任务与调度接口；保留既有应用和记录标识。

**Tech Stack:** Vue 3 / Vuetify / Vite、Django、MySQL、Pandas、OpenPyXL、原 PipeCloud 解析器和施工算法。

**Spec:** `docs/development/specs/2026-12-22-pipecloud-adaptation-design.md`

## Global Constraints

- 应用可以先人工搭建普通表单，之后在同一应用启用 PipeCloud。
- 先打通新数据，不自动导入历史库；初始化文件只允许成功导入一次。
- MySQL 任务队列、文件中心和 CMS 表单服务继续承担公共能力。
- 手机端暂不开放；前后端插件版本同步提升。
- 同名人工表单不自动认领，人工菜单编排保留，已有业务数据不覆盖。
- 保留未提交工作；未经授权不提交、推送、合并或发布。

## Review Focus

- 已有普通表单与插件标准表单同名：启用不得隐式接管、限制共享或改写数据（任务 2）。
- 两次启用或初始化中断：不重复创建表单/菜单，错误保留可恢复进度（任务 1、2）。
- 插件全局停用：普通应用和原人工表单仍可访问（任务 1、3）。
- 生成后的输入变化或重复确认：整体拒绝过时结果，重复确认不重复写入（任务 4）。
- 施工完成、计划撤回和滚动交错：完成状态、工序关联和库存流水一致（任务 5）。

## Task 1: 应用插件关联和升级

**Files:** `backend/platform_core/{models.py,applications.py,registry.py,lifecycle.py}`、新增 `backend/platform_core/application_features.py`、新增 migration 和 `test_application_features.py`；公共路由及 `backend/pipecloud/views/core.py`。

**Interfaces:**
- 新模型 `ApplicationPlugin(project, plugin_id, initialized_version, revision)`，唯一 `(project, plugin_id)`。
- `enable_application_plugin(project, actor, plugin_id) -> ApplicationPlugin`；`application_plugins(project, permissions) -> list[dict]`。
- 插件清单新增 `application_extension`，允许扩展插件使用原初始化契约而不声明默认应用。
- `GET projects/<id>/plugins/` 返回可用功能及关联状态；`POST projects/<id>/plugins/<plugin_id>/enable/` 启用或恢复初始化。
- 应用描述增加 `enabled_plugins` 与 `plugin_entries`；普通应用入口保持 `/apps/<id>`。旧创建请求 `plugin_id=pipecloud` 兼容为创建后启用。

- [x] 添加独立 MySQL 测试：已有应用启用、无权调用、重复启用、初始化失败后重试、全局停用后普通应用可见、跨应用调用。
- [x] 先运行新测试，确认缺少模型/API 的失败。
- [x] 实现关联、通用扩展契约及权限检查；新增迁移复制既有 PipeCloud 登记和初始化版本，不删除原应用或表单。
- [x] 保持其他插件默认应用和数据包机制兼容，修正应用可见性、任务授权和生命周期消费方。
- [x] 运行 `backend/.venv/Scripts/python.exe backend/manage.py test platform_core.test_application_features --keepdb --noinput`；期望通过。

## Task 2: 菜单分组与安全初始化

**Files:** `backend/plugins/pipecloud/{bootstrap.py,services.py,manifest.py}`；新增 `menus.py`、菜单配置 JSON、`test_menu_provisioning.py`。

**Interfaces:** `provision_menu(project) -> dict` 以设计中的 45 个角色解析绑定表单，生成稳定 `pipecloud` 根分组及功能子分组；返回菜单版本和新增/归组节点数。

- [x] 添加测试：45 角色全部出现且无重复；人工表单与看板保留；根目录的已绑定表单归组；人工子分组保留；同名兼容人工表单不被认领；重试不重复。
- [x] 运行测试确认失败；实现版本化 JSON 和菜单事务，写入旧菜单快照。
- [x] 修改初始化来源记录，使中断恢复只认已有绑定或明确初始化凭据；普通同名表单要求显式处理。
- [x] 前后端 PipeCloud 初始升级为 `2.2.0`，初始化版本递增，后续阶段按实际变更同步更新。
- [x] 运行菜单、初始化、到货、材料锁定测试；验证重复初始化、既有绑定保持不变。

## Task 3: 应用内按需启用界面

**Files:** `frontend/src/{App.vue,views/Application.vue,views/SystemSettings.vue,platform/applications.js,platform/plugins/registry.js}`；插件内新增 `EnablePanel.vue`，更新 `Workspace.vue`、`Shell.vue`、`manifest.js`；应用与设置浏览器测试。

**Interfaces:** `applicationFeatures` 注册通用应用级功能配置组件，消费应用元数据 `enabled_plugins` 和 `plugin_entries`；启用成功刷新现有应用和表单菜单。

- [x] 添加浏览器检查：普通应用先建表写数据，再启用 PipeCloud，原表可用且出现嵌套分组；重复启用不重复；无权用户无启用按钮且 API 拒绝。
- [x] 实现公共应用级功能面板扩展；移除创建弹窗中的 PipeCloud 应用类型选项，保留其他插件契约兼容。
- [x] 已启用应用展示工作台入口；设置分区、设计页签和插件上下文按应用启用状态判断。
- [x] 执行前端插件检查、构建及真实接口桌面验收，更新旧应用类型语义测试。

## Task 4: 计划生成、暂存及确认

**Files:** 新增 `backend/plugins/pipecloud/{plan_jobs.py,plan_stages.py,plan_algorithms.py}`、凭据模型及 migration；更新 `legacy.py`、`manifest.py`、`record_validation.py`；前端 `business/api/workflow.js` 及相关模块。

**Interfaces:** `pipecloud.plan` 公共任务接受 `{operation, options}`；`plan_stages.preview(ctx, token, file_id, sheet)`、`commit(ctx, token)`、`discard(ctx, tokens)`；输出保持 `stageToken`、`stagedFiles` 等现有预览组件契约。

- [x] 以原项目 `prefab_database` 的计划生成、暂存代码和现有复制算法确定确定性夹具；写防腐、下料、焊接、总排产的生成/确认测试。
- [x] 测试生成不写正式计划、重复确认幂等、跨应用/无权限拒绝、输入版本变化整体回滚、放弃/取消不影响正式数据。
- [x] 将计算适配到授权的表单 dataframe 和公共任务；输出走文件中心，凭据绑定输入版本和输出白名单。
- [x] 在项目锁及单个事务中确认业务表单、计划关联与审计，库存按原阶段含义处理。
- [x] 接通旧兼容 URL 和前端任务查询/预览；运行相关 MySQL 测试及浏览器生成→预览→确认验收。

## Task 5: 计划查询、施工完成与滚动

**Files:** 新增 `backend/plugins/pipecloud/{plan_queries.py,plan_execution.py,plan_rollover.py}`；适配 `legacy.py`、清单任务和前端计划 API；新增 `test_plan_execution.py`。

**Interfaces:** 查询输出匹配 `business/views/PlanViewer`；保存接收记录版本和允许的完成字段；日期移动、删除、补丁导入导出均按当前应用重新解析业务记录。

- [x] 对照原 `plan_completion.py`、`plan_rollover.py` 和 `views/plans.py`，测试今日/历史/未来的可写字段、关联工序和库存消耗。
- [x] 实现计划列表、工作表、日历/甘特和业务看板；保存及补丁复用 CMS 校验/审计。
- [x] 接通完成同步、未完成滚动的公共调度任务，以应用/工序/业务日期幂等执行。
- [x] 测试已完成记录撤回限制、重复完成和重复滚动、日期冲突、并发修改、失败回滚；桌面执行完整业务闭环。

## Task 6: 解析与模型

**Files:** 新增插件内解析适配模块和任务；使用现有 Parser/IDF 角色与公共文件；更新 `urls.py`、`legacy.py` 及前端解析 API。

**Interfaces:** 公共任务 `pipecloud.parse`；结果凭据、工作表预览、模型预览与确认保持原页面契约，业务写入使用 `Repository`。

- [x] 从只读原项目提取所需 IDF/PCF 解析模块和依赖，保留来源记录；添加小型解析文件夹具与期望字段。
- [x] 实现上传→任务→结果预览→模型确认；初始化 Excel 仍使用现有一次导入服务。
- [x] 测试格式校验、取消、失败回滚、重复确认、跨应用拒绝和大几何文件承载；不调用旧 ORM 或旧登录服务。
- [x] 运行解析集成测试、插件边界检查和桌面真实接口验收。

## Task 7: 三维、业务库及文件导出

**Files:** 插件内新增模型查询、工厂查询和导出模块；更新 `legacy.py`、`urls.py`、前端对应 API 与业务库元数据。

**Interfaces:** 管段、模型、工厂查询保持原 UI 响应；`pipecloud.export` 任务生成当前应用授权数据的 Excel/ZIP，文件中心负责下载。

- [x] 测试模型缺失、元件不能渲染说明、授权过滤、分页、无权/跨项目下载和任意路径拒绝。
- [x] 实现表单与文件查询、IDF 模型分片和工厂读取；大数据分页返回正确总数。
- [x] 实现导出文件树、后台打包及下载，修正前端写请求使用公共 CSRF 封装。
- [x] 执行业务查询、导出及桌面三维验收，验证原始数据和输出隔离。

## Task 8: 教程、迁移及整体回归

**Files:** `frontend/src/plugins/pipecloud/{helpCatalog.json,helpTopics.js}`；接入/验收文档；相关测试和契约产物生成器。

- [x] 逐篇按真实可用入口、前置条件、保存边界和失败反馈更新教程；移除过时设置、示例页和追加/覆盖说明。
- [x] 验证空 MySQL 库迁移、已有库迁移、重复初始化和旧应用菜单升级；不对本地开发库自动执行数据升级。
- [x] 运行 Django 检查、插件及平台受影响测试、组合/版本检查、前端插件测试与构建。
- [x] 执行真实 MySQL 桌面完整流程，标明真实工程数据尚需的人工验收。
- [x] 按 `superpowers:executing-plans` 在实现完成后进行独立审阅并修复问题；记录验证和未完成项，不自动提交。

## 执行约定

用户已确认设计并明确要求继续实施。本会话采用 Native 方式由主代理逐项实现；技能中的再次选择执行方式不增加重复确认。设计审查已完成，无重要未决问题；后续仅对影响业务含义或数据处理的实际问题提问。
