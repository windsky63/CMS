# 预制深度与 PCF/IDF 解析

`prefab_depth` 1.1.0 与 PipeCloud 3.0.0 使用 `pcf_idf` 1.1.0 的共享能力。解析实现来自同级目录 `预制深度算法/循环重构运行/source_parsers`；计算规则来自其 `prefab_engine`，来源散列和移植说明分别位于两个插件的 SOURCE.json。不需要原目录继续存在。

## 使用

1. 启用 `pcf_idf` 和 `prefab_depth`，在 CMS 选择“预制深度”应用；也可以创建更多预制深度应用，各自隔离文件与任务。
2. 默认选择“应用文件”：选择保存该工程 PCF/IDF 的来源应用，勾选已有文件，无需再次导入。可在“核对所选文件与所属单元”中统一或分别填写单元。同一单元不能有同名文件；每次最多 100 个设计文件、总计 256 MiB。
3. 核对分料长度、PCF 管线字段和计算策略。默认沿用源算法 policy.json。可选外部表使用 XLSX，只在计算完成后补充业务资料。
4. 提交后台任务。可查看进度、取消任务、切换最近任务、分页查看结果、下载工作簿与完整核查资料。任务和文件同时保留在后台任务中心、文件中心。

“PCF/IDF 解析”也注册为应用设计页签，可在当前应用独立解析和下载材料、焊口工作簿与完整模型 JSON。该插件不创建默认应用。入口 `/pcf_idf?project_id=<应用编号>`。

项目资料可先在普通应用中通过共享解析页批量导入，或在文件中心上传。预制深度的“批量导入设计文件”会进入来源应用的共享解析页；原始文件继续由来源应用管理。“本地上传”作为补充输入方式保留。

`/prefab_depth?project_id=5` 中的 5 是结果所在应用的内部编号。页面显示结果应用名称；“来源项目应用”独立选择，可以与结果应用不同。不会以来源编号替换 URL 的操作上下文。

运行需要对应插件 `.run`、`.view` 及应用 `project.view`、`project.edit` 权限。结果预览检查 `.view`、任务所有权和当前应用范围；普通用户查看自己的任务，管理员可查看当前应用内任务。下载使用文件中心的应用权限和固定文件版本。源文件或外部表被替换、回收后，未完成任务会拒绝继续；历史结果使用当时版本保留，不自动重新计算。

复用已有文件仅要求在来源应用有读取权限，不要求来源应用启用预制深度，也不要求来源编辑权限。表单附件继续检查来源表单访问范围；无权读取的文件不会出现在选择器中。任务排队和执行、保存结果前重新校验来源权限及文件版本；撤权或源应用停用会阻止继续。读取文件只在临时工作目录物化，不在目标应用重复创建原始文件记录；结果与可选外部补充表归当前结果应用。

## 启动与升级

安装 `backend/requirements.txt`，前后端配套部署并重启。应用排序新增 `pipecloud.0008_project_sort_order` 迁移，仅增加排序字段；现有应用初始保持编号顺序。执行 migrate；本轮不增加业务表初始化数据。numpy 已显式声明，保留 ERP 的 pandas>=2.2,<3 范围。

若部署使用 `backend/.plugin-state.json` 或显式 `ERP_ENABLED_PLUGINS`，升级时必须将 `pcf_idf` 加入原来启用 pipecloud 的集合；要启用预制深度则再添加 `prefab_depth`。旧的显式启用列表缺少依赖时，平台会拒绝启动，不能只更新前端资源。

PipeCloud 3.0.0 删除整个 `pipecloud/legacy/` 路由及旧解析接口，不提供别名或重定向。业务操作改用 `pipecloud/business/`。升级前完成或取消旧 `pipecloud.parse` 任务；历史已发布模型不删除。使用 PipeCloud 文件解析页面的角色需配置 `pcf_idf.view`、`pcf_idf.run`，模型发布还需 PipeCloud 计算及目标表单写入权限。

后台任务需要现有工作进程：

```powershell
cd backend
.venv/Scripts/python.exe manage.py job_worker
```

计算在独立、隐藏的单进程内运行，不嵌套启动算法进程池；并行任务数量由现有工作进程管理。主任务每 0.5 秒检查取消、超时和权限，异常时终止计算进程并清理临时目录。计算进程也监测父进程存活；外层监督器强制结束父进程时，计算进程会退出，并由隐藏清理进程等待其退出后回收本次经过路径校验的临时目录。仅成功结果原子发布；失败上传产生的未关联物理文件按平台孤儿文件清理规则回收。

## 输出和业务边界

- 算法工作簿保留 S/F、管段编号、源身份、规则和核查页；报告含寸径加权预制率及约束检查结果。
- 核查包保留原算法输出、来源清单、散列、策略和代码快照；不携带用户机器上的历史项目、模型或备份。
- `human_review=pending` 保持原算法含义，结果需要人工复核。有限搜索稳定不代表全局最优。
- 不自动写入 pipecloud 的初始化焊口库、材料库或排产计划。PipeCloud 页面直接调用共享解析服务；PCF、IDF 都使用统一材料表、焊口表和模型结构。核对后通过新的模型发布操作写入 PipeCloud 模型索引。
- 不接入 Navisworks 着色或 pywin32；这些是源项目独立工具。
- 结果文件引用保存在任务结果中，输入文件引用保存在任务参数中；不额外创建业务表。具有应用编辑权限的用户仍可通过文件中心回收未绑定业务记录的文件，回收后相关预览/下载会明确报错，先恢复文件再访问。

## API 与插件服务

相对 `/api/pipecloud/`：

| 操作 | 路径 |
| --- | --- |
| 独立解析上传并排队 | POST `pcf_idf/uploads/?project_id=...` |
| 解析结果分页 | GET `pcf_idf/jobs/<id>/result/?project_id=...` |
| 发布到 PipeCloud 模型索引 | POST `pipecloud/models/publish/?project_id=...`，JSON `{"job_id": 解析任务编号}` |
| 计算默认参数及范围 | GET `prefab_depth/configuration/?project_id=...` |
| 计算上传并排队 | POST `prefab_depth/uploads/?project_id=...` |
| 可读取的来源设计文件 | GET `prefab_depth/sources/files/?project_id=结果应用&source_project_id=来源应用` |
| 复用已有文件提交计算 | POST `prefab_depth/runs/?project_id=结果应用` |
| 计算结果分页 | GET `prefab_depth/jobs/<id>/result/?project_id=...` |

上传为 multipart：`files` 多文件、`units` 为与文件同序的单元名称 JSON 数组、`options` 为 JSON 对象。计算可带 `external` XLSX。分页使用 `sheet`、`offset`、`limit`，每次最多 200 条。任务状态、取消与下载复用 `platform/jobs/`、`platform/files/`。

复用已有文件同样使用 multipart：`source_project_id` 为来源应用编号，`files` 为 JSON 数组 `[{"id": 文件编号, "revision": 文件版本, "unit": "单元名称"}]`，`options` 为计算参数 JSON，可带 `external`。文件列表支持 `search`、`page`（每页 50 个），仅列 PCF/IDF。

## 应用顺序

后台“应用管理”中，管理员拖动手柄即可自动保存全局顺序；手柄支持方向键。首页和其他应用选择器沿用此顺序，普通用户只看到有权限的子集。搜索状态下暂停拖动，避免只提交部分列表。并发修改返回冲突并刷新，失败不保留未保存顺序。API 为 `POST projects/order/`，JSON 包含 `order` 与 `previous_order` 两个完整编号数组。

跨插件只能导入 `plugins.pcf_idf.api`。`parse_files(paths, project_name, options=None, *, units=None)` 返回 schema=1 的 model、sheets；`parsed_result(ctx, job_id)` 读取属于当前应用且可访问的已完成解析结果及文件版本。源事实读取接口 `pcf`、`idf` 仅在 `parser_session()` 内使用，避免解析选项污染。新增语法解析逻辑应放在共享插件，预制规则仍归算法插件。

## 验证

后端纯服务与算法测试：

```powershell
cd backend
.venv/Scripts/python.exe -m unittest plugins.pcf_idf.tests
.venv/Scripts/python.exe -m unittest discover -s plugins/prefab_depth/tests -t .
.venv/Scripts/python.exe -m unittest plugins.pcf_idf.test_process_guard
```

数据库集成测试使用独立 MySQL 测试库，覆盖两个插件的上传、任务、预览、结果范围及 PipeCloud 正式业务路由和模型发布。执行 `manage.py test` 前确认测试库名称，勿指向开发业务库。前端执行 `npm run test:plugins`、`npm run build`，后端执行 `check`、`check_plugin_boundaries` 和插件组合检查。

可选浏览器验收使用 `plugins.prefab_depth.test_browser`：设置 `ERP_BROWSER_URL` 为运行中的 Vite 地址，`ERP_PLAYWRIGHT_MODULE` 为已安装的 playwright/playwright-core 模块路径，`ERP_BROWSER_EXECUTABLE` 为 Chrome/Chromium 可执行文件。测试使用独立测试库及 LiveServer，浏览器请求转发到测试服务，覆盖两个插件的上传、任务、预览、下载、刷新恢复和手机布局。

### 首轮接入验证记录（2026-12-22）

- 独立 MySQL 测试库 `test_erp_prefab_integration_20261222`：后端 211 项测试中 210 通过、1 项可选浏览器测试在常规运行中跳过；该浏览器测试另行运行通过。
- 覆盖 pipecloud 原 PCF/IDF 上传、预览及确认流程；覆盖来源身份、单元隔离、参数隔离、文件版本、跨应用访问、父进程终止及临时目录回收。
- 前端 12 项契约和文件单元映射测试通过，生产构建通过；72 种有效插件组合通过。
- Django 检查、插件导入边界、无意外迁移检查通过。使用合成工程样例验证，实际工程结果仍按原算法要求人工核查。

### 删除兼容接口后的验证

- 旧路由返回 404，旧解析任务及 PCF 适配不再注册或导出；正式路由及 PCF/IDF 模型发布已验证。
- 最终针对性回归 223 项：222 通过，1 可选浏览器项在常规运行中跳过。覆盖模型发布幂等、跨应用拒绝、源文件版本及长单元/文件名、模型原始身份回读。
- PipeCloud 浏览器验收通过排产、完成状态保存、共享解析、模型发布、管段查看和批量导出。前端 12 项测试及构建、72 种有效插件组合检查通过，无新增迁移。

### 应用排序与来源文件复用验证

- 最终后端 229 项中 227 通过、2 个可选浏览器项跳过；两项浏览器验收单独通过，前端 13 项及构建通过，72 个有效插件组合通过。
- 已验证管理员排序、陈旧顺序冲突、排序升级及重复迁移，来源只读权限、表单文件范围、撤权、文件版本，以及结果保存到目标应用且原文件不重复入库。
- 浏览器实际拖拽后刷新保持顺序，切换输入模式清空旧选择，选择已有设计文件完成计算与下载，全程没有重新上传原文件；手机宽度布局通过。
- 本轮新增排序迁移已应用于当前开发库。其他开发环境拉取后执行 `python manage.py migrate`。
