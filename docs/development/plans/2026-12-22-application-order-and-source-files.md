# 应用排序与已有设计文件复用 Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans in this session. Preserve the current feature branch and all existing work; no commits, pushes or deployment.

**Goal:** 应用管理拖拽排序持久化；预制深度以项目应用中的已有文件为主要输入，避免重复导入，并优化页面。

**Architecture:** Project 增加排序字段并新增迁移，平台目录提供管理员排序操作及并发检查。预制深度明确区分结果应用和来源应用，通过来源 Context 读取文件、目标 Context 保存结果，任务执行时持续复验两侧权限与文件版本。公共任务界面以 source 插槽和 submitJob 回调承载插件输入。

## Global Constraints

- URL project_id 继续标识结果所在应用，不以来源应用替换安全上下文。
- 原文件不跨应用复制入库，不创建文件共享授权，不绕过表单范围或文件访问权限。
- 读取来源应用仅需已有读取权限；提交计算还需目标应用计算、编辑权限。
- MySQL 独立测试库；新增迁移不修改历史迁移，不覆盖现有数据。

## Tasks

- [x] 应用排序：`Project.sort_order`、迁移、`applications.reorder_applications(actor, order, previous_order)`、POST projects/order/；验证管理员、完整列表、重复 ID、并发冲突和稳定目录顺序。
- [x] 文件目录：平台 files 增加只读设计文件查询（项目文件及有权读取的表单文件），支持搜索、分页；验证来源应用、表单访问和回收站过滤。
- [x] 预制任务：GET prefab_depth/sources/files/、POST prefab_depth/runs/ 接受 source_project_id 与已有文件版本列表；公共执行服务接受 source_context，外部补充表及输出仍归目标应用。验证无重复 StoredFile、跨应用读取、撤权、版本变化和正常输出。
- [x] 页面：应用管理拖动手柄自动保存；预制深度显示结果应用、来源应用和文件选择，默认复用已有文件，保留本地上传选项；分组参数和结果摘要，适配窄屏。
- [x] 验证：相关 MySQL 测试、迁移前后及重复执行、前端契约测试和构建、真实浏览器排序与已有文件计算验收、独立审阅。

## Decisions

- 来源应用和结果应用可以不同；有读取权限的来源不要求开启预制深度插件。
- 管理员维护全局应用顺序，普通用户按该顺序查看有权访问的子集。排序检查提交时的完整顺序，避免静默覆盖别人的操作。
- 默认选择已有文件；本地上传是补充方式。项目原始设计资料继续由其所属应用文件中心管理。

## 完成记录

- 新增迁移 `pipecloud.0008_project_sort_order`，在独立测试库验证旧结构升级、数据和初始顺序保留、重复执行；已在当前开发库执行。
- 最终后端 229 项（227 通过、2 项可选浏览器测试跳过），两项浏览器测试单独通过；前端 13 项及生产构建通过，72 个有效插件组合、Django 检查和插件边界通过。
- 浏览器验证拖动顺序刷新后持久化、已有文件计算与下载、模式切换清空旧选择、手机布局及结果应用名称可见；没有上传原文件请求，来源 StoredFile 数量保持 1。
- 独立只读审阅未发现重要问题。修改保留当前任务分支，不提交或推送。
