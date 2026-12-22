# 预制深度与共享解析 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将当前预制算法接入 ERP，并统一两项业务使用的 PCF/IDF 解析器。

**Architecture:** pcf_idf 公开文件解析及受控计算任务基础服务；prefab_depth 持有算法规则及计算工作台。pipecloud 页面直接使用共享解析接口并以专用业务操作发布模型，不变更历史模型。

**Tech Stack:** Django、MySQL、Vue 3、Vuetify、pandas、numpy、openpyxl。

**Spec:** docs/superpowers/specs/2026-12-22-prefab-depth-design.md

## Global Constraints

- 两插件依赖 pcf_idf 的 api.py；前后端版本、依赖相同。
- 不覆盖已有数据；不复制客户资料、历史运行及 Navisworks 工具。
- MySQL 独立测试库；不使用 SQLite；未经授权不提交或推送。
- 保留工作区既有修改；当前分支 feat/prefab-depth-parser。

## Review Focus

- 同名源文件必须保持来源身份，不能静默覆盖。
- 解析选项不能在任务之间污染。
- 下载、预览、任务执行必须拒绝跨应用文件和结果。
- 取消、超时或权限撤销必须终止计算子进程。
- 新 PCF 解析不能改变 pipecloud 既有确认行为。

### Task 1: 共享解析服务及 pipecloud 适配

**Files:** backend/plugins/pcf_idf/{api.py,parsing.py,parsers/,tests.py,manifest.py}; backend/plugins/pipecloud/{model_publication.py,business_views.py,manifest.py}; frontend/src/plugins/{pcf_idf,pipecloud}/manifest.js。

**Interfaces:** parse_files(paths, project_name, options=None, *, units=None) 返回 model、sheets；parsed_result(ctx, job_id) 返回已授权的共享解析结果；pcf、idf、reference_identity 与 parser_session 通过 api.py 提供算法所需源事实接口。

- [x] 写并运行解析合成样例测试，先确认导入失败。
- [x] 移植当前 source_parsers 并记录散列；隔离可变选项；实现纯服务及旧工作表适配。
- [x] pipecloud 调用 api.py，声明依赖并同步版本；验证 IDF/PCF 契约。

### Task 2: 算法移植与隔离执行

**Files:** backend/plugins/prefab_depth/{engine/,policy.json,algorithm.py,options.py,runner.py,tests/}; backend/plugins/pcf_idf/process_guard.py；backend/requirements.txt。

**Interfaces:** algorithm.run(input_file, output, policy_file=None, jobs=1, ...) 输出 report.json、result-运行后.xlsx 和核查资料；runner.execute(configuration) 以 JSON 参数文件接收受控输入，主任务检查取消及授权。

- [x] 移植源规则测试并验证缺失模块失败。
- [x] 调整包导入、解析公开服务与快照目录，保留算法逻辑。
- [x] 验证 ERP pandas 范围兼容，显式声明 numpy；运行算法单元测试。

### Task 3: 上传、任务、预览与权限

**Files:** backend/plugins/pcf_idf/{workflow.py,views.py,urls.py}; backend/plugins/prefab_depth/{workflow.py,views.py,urls.py,manifest.py}; 对应集成测试。

**Interfaces:** GET 配置；POST multipart 上传并排队；GET jobs/<id>/result/ 分页预览；平台任务与文件 API 负责查询、取消及下载。

- [x] 编写跨应用拒绝、版本变化、取消及两类任务端到端测试。
- [x] 复用平台文件/任务，限制输入数量/大小/参数；按来源文件夹保存原文件名并提供显式身份。
- [x] 原子发布结果及文件引用，结果分页并检查任务所有权；执行任务时隔离子进程并终止取消工作。
- [x] 在独立 MySQL 测试库运行集成测试。

### Task 4: 两个插件的前端与接入文档

**Files:** frontend/src/plugins/{pcf_idf,prefab_depth}/；docs/plugins.md；docs/prefab-depth.md；scripts/check_plugin_combinations.py。

**Interfaces:** 工作台通过现有 requestJson/postForm、应用上下文、文件和任务接口消费 Task 3。

- [x] 实现应用工作台、解析设计页签、文件列表、参数输入、任务进度/取消、分页预览与下载。
- [x] 注册默认预制深度应用和共享解析页签，不添加中央业务分支。
- [x] 更新组合探针与维护文档，运行 Django 检查、插件边界、前端测试和构建。
- [x] 最终独立审阅并修复重要发现，记录未执行检查；不提交、推送或发布。

## 执行记录

- 2026-12-22：用户批准设计并要求开始；在当前会话执行，不再次请求过程确认。
- 为保留用户未提交修改，在同一工作区的新分支开发，不移动已有文件。
- 独立审阅指出多文件多管线身份冲突、父工作进程强制退出可能遗留计算；均先增加失败回归，再修复并验证。文件单元重排和应用切换的陈旧响应问题也已修复。
- 补充单元隔离：不同单元分别执行几何连接与分料规则，再组合模型；避免坐标重合产生跨单元推导焊口。
- 任务与文件引用保存在既有 Job 参数/结果中，不新增模型或业务表；文件中心保留显式回收能力，详见使用说明。
- 最终验证：后端 211 项（210 通过，常规运行跳过 1 项可选浏览器测试）；浏览器测试另行运行通过；前端 12 项通过，生产构建通过；72 种有效插件组合通过；Django check、边界、无迁移检查及 git diff --check 通过。

## 用户后续修订：删除兼容接口

- 删除 AGENTS.md 的旧 API 兼容要求。
- 删除 pipecloud.parse、旧设计上传/预览/确认路由和旧 PCF 适配；整个 legacy 路由退出，其他业务迁至 business。
- 页面直接调用 pcf_idf 上传和预览，新增 pipecloud/models/publish/；PCF/IDF 均可幂等发布，校验应用、任务所有权、文件版本与权限。
- PipeCloud 前后端版本改为 3.0.0，不增加模型迁移、不改历史记录。
- 回归补充：长来源标识使用稳定短索引，完整标识保留模型 JSON；Windows 长输入路径和临时目录回收支持扩展路径。
- 本轮最终针对性回归 223 项（222 通过、1 可选浏览器项跳过），PipeCloud 浏览器业务验收另行通过。前端 12 项及构建、72 插件组合、Django 检查、边界及无迁移检查通过。
