# 看板画布与展示完善 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 移除流程中心设计卡片，完成分类组件、先放置后配置、四方向布局与全屏。

**Architecture:** 看板插件内维护页面草稿，沿用应用配置 revision、审计与公开 API。布局使用十二列及显式换行，旧数据按原宽度自然排列；所有写操作通过后端校验。

**Tech Stack:** Vue 3、Vuetify、ECharts、Django、MySQL。

**Spec:** `docs/development/specs/2026-12-24-dashboard-designer-design.md`

## Global Constraints

- 不覆盖现有未提交工作，不提交、推送或生成部署产物。
- 不增加依赖，不改模型或迁移；所有看板合计最多20组件。
- 悬停提示使用 v-tooltip；保留插件注册与来源权限。
- 用户已要求开始实施，本会话直接执行，不再次等待流程性审批。

## Review Focus

- 跨页面保存保留其他页面组件。
- 无数据源草稿不能写入后端，切换选中组件保留修改。
- 旧宽度8/9及缺少换行标记的布局保持兼容。
- 版本冲突不清除本地草稿。
- 全屏退出、刷新及页面切换不泄漏监听器或丢失草稿。

### Task 1: 布局、组件目录与服务端契约

**Files:** 新建 `frontend/src/plugins/dashboard/layout.js`、`catalog.js`、`chartOptions.js` 与 `frontend/tests/dashboard-layout.test.mjs`；修改 `backend/plugins/dashboard/services/boards.py`，新建 `backend/plugins/dashboard/test_components.py`。

**Interfaces:** `placeWidget(widgets,moving,targetId,position)` 返回新数组或null；`widgetStyle(widget)` 返回网格样式；`chartOptions(kind,rows,dimensions,metrics)` 生成 ECharts 参数。新增 `start_row` 布尔值与 `metric/horizontal_bar/area/donut` 图表标识。

- [x] 写布局、查询兼容、图表配置及后端类型/权限测试，运行观察失败。
- [x] 实现四方向布局，保持输入不变、每排最多四组件、旧宽度兼容；后端严格验证新属性和类型。
- [x] 运行 Node 针对性测试与独立 MySQL 看板测试。

### Task 2: 页面草稿、属性面板与全屏

**Files:** 重构 `frontend/src/plugins/dashboard/MetricBoard.vue`、`MetricChart.vue`；新建 `WidgetProperties.vue`、`WidgetContent.vue`；修改 `frontend/src/views/Application.vue` 的看板组件 ref。

**Interfaces:** 属性面板编辑选中草稿对象；`discard()` 对外暴露未保存检查；统一页面保存时保留其他页面；全屏覆盖整页或单组件。

- [x] 更新浏览器验收脚本覆盖添加占位、配置、拖拽、保存、切换页面、全屏、明细与历史。
- [x] 实现分类目录、草稿编辑、保存前校验及失败保留，支持多指标和至多三个分组，保留旧复杂查询。
- [x] 实现全屏及图表点击明细，恢复原布局并清理生命周期资源。
- [x] 运行构建和浏览器验收。

### Task 3: 流程中心与文档

**Files:** `frontend/src/plugins/approval/Workflows.vue`、前后端 dashboard/approval manifest、`docs/platform-metric-boards.md`、`docs/platform-approval-rules.md`。

- [x] 删除流程中心整张定义卡片，保留表单设计入口和发起审批。
- [x] 同步前后端插件版本、当前使用说明。
- [x] 执行前端构建、后端 check、相关测试；最终审查改动并记录结果，不提交。

## 执行记录

- 已从当前开发分支建立 `feat/dashboard-canvas-and-fullscreen`，保留全部现有未提交修改。
- 参考用户提供的氚云截图，沿用分类图表和右侧属性交互，不引入新的数据权限模式。
- Task 1: complete。新增组件目录、布局与图表选项模块；前端6项针对性测试通过，后端严格校验新类型与换行。
- Task 2: complete。画布先放置后配置，属性与布局进入本页草稿，保存保留其他页面；全屏、明细、历史、离开检查均已接通。
- Task 3: complete。移除流程中心设计卡片，版本同步为 dashboard 1.6.0 / approval 1.5.5，已更新当前说明。
- 独立审查发现并修复：Vuetify 字段未继承原生 fieldset 禁用状态；提交快照与当前草稿可能不一致；HTTP 局域网 randomUUID 不可用。审查复核无阻塞问题。
- 浏览器验证另修复：空画布未命中目标时的空对象访问、全屏层被应用顶栏遮挡、保存期间业务组件重绘导致明细交互中断。
- 已验证：前端45项测试通过；独立 MySQL 下13项后端/真实Chrome测试通过（含4条浏览器链路）；前端构建、Django check、插件版本检查通过。
- 构建仍提示既有大包及 lottie-web eval 警告。没有数据库结构变更，没有生成部署包，没有提交或推送。

## 后续：设计区域与布局容器

- [x] 移除应用设计内容区重复标题，压缩页签间距。
- [x] 通过 ApplicationTree 分组切换事件，把展开状态按应用保存到 sessionStorage；搜索展开不覆盖原状态。
- [x] 新增1至4列的布局容器，移除属性中的“另起一行”，保留旧数据兼容；容器仅一层。
- [x] 根组件与列内组件可移动、交换，减少列数与移除容器保留内容；复制容器时重建全部ID。
- [x] 后端递归验证子组件、全局ID及总数，查询与明细可定位列内组件；默认初始化容量计算包含内容组件。
- [x] 真实浏览器验证布局添加、属性配置、复制、移除、减列、历史恢复、子组件明细及全屏，并验证PipeCloud业务面板。
- [x] 独立审查发现并修复根位置与列内容交换时的旧换行标志继承问题，新增失败后通过的回归测试。

本轮插件版本为 dashboard 1.7.0。后端与真实浏览器16项已通过；前端新增容器测试纳入标准脚本。当前使用说明同步更新，无数据库结构变更。

## 后续：画布内直接编辑（1.8.0）

- [x] 容器及未选中组件时收起右侧设置，释放画布宽度；通用设置移除名称与高度。
- [x] 双击标题或 Enter/F2 直接改名，输入即时进入草稿，确认/失焦完成，Esc恢复。
- [x] 标题栏直接增减列，继续保留减少列数时的内容移回规则。
- [x] 顶层组件底边拖拽高度，方向键微调，Esc取消，pointer capture及卸载清理。
- [x] 固定高度模式使用布尔配置 `fixed_height`，严格后端验证，旧配置保持最小高度；超出内容内部滚动。
- [x] 更新普通/关联统计、PipeCloud业务面板与英文界面的真实浏览器交互脚本。
- [x] 独立检查定位窄屏固定容器行高挤压，新增2至4列窄屏回归：移动端自动撑高，切回桌面恢复原高度。

已通过前端50项测试，以及独立MySQL和真实浏览器17项回归（含5条浏览器链路）；窄屏修复后普通与关联两条完整浏览器链路再次通过，覆盖2至4列堆叠及返回桌面尺寸。最终前端构建、Django check与插件版本校验通过。未修改模型及迁移，未提交或推送。
