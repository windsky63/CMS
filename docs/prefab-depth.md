# 预制深度与 PCF/IDF 解析

`prefab_depth` 1.4.0 与 PipeCloud 使用 `pcf_idf` 1.5.0 的共享能力。解析实现来自同级目录 `预制深度算法/循环重构运行/source_parsers`；计算规则来自其 `prefab_engine`，来源散列和移植说明分别位于两个插件的 SOURCE.json。不需要原目录继续存在。

## 使用

1. 启用对应插件后，从 CMS 首页进入插件自带的“PCF/IDF 解析”或“预制深度”默认应用。两个插件均不提供新建此类应用的入口，后端也拒绝额外创建和删除。停用插件后入口隐藏，原文件、任务及数据保留；预制深度依赖解析插件。
2. 默认选择“云端上传”：选择保存该工程 PCF/IDF 的来源应用，勾选已有文件，无需再次导入。可在管理器中统一填写单元，或切换“仅看已选”逐文件填写。同一单元不能有同名文件；文件数量和总容量不限。本地上传单文件最大 1 GiB，文件中心上传及云端复用不受该大小限制。
3. 核对分料长度、PCF 管线字段和计算策略。默认沿用源算法 policy.json。可选外部表使用 XLSX，只在计算完成后补充业务资料。
4. 提交后台任务。可查看进度、取消任务、切换最近任务、分页查看结果、下载工作簿与完整核查资料。任务和文件同时保留在后台任务中心、文件中心。

“PCF/IDF 解析”使用插件默认应用，入口 `/pcf_idf?project_id=<默认应用编号>`，不出现在应用设计页签中。页面先显示上传设计文件卡片，下方显示任务与结果。与预制深度相同，支持选择来源应用已有的 PCF/IDF 或本地上传，解析后下载材料、焊口工作簿与完整模型 JSON。共享解析 API 继续供 PipeCloud 和预制深度使用。

两个插件的来源选择复用与文件中心相同的 `FileManager.vue`，通过功能参数关闭编辑、删除、上传等管理动作，保留目录与文件选择、路径导航、列表/图标切换和单元编辑。云端/本地切换、任务提交、文件上传与单元填写外层均复用平台 FileJobWorkspace，上传设计文件卡片在任务与结果卡片上方，卡片标题、间距和按钮遵循同一组件规则。来源候选改为与文件中心一致的文件夹浏览，目录和文件合计每页 50 项；“仅看已选”也在同一管理器内分页展示，每页最多 50 项，不另建下方列表。文件夹选择仅记录目录规则，默认包含子目录，不提前枚举文件，不限制总文件数量。上传区支持点击、拖放与粘贴文件，行列表展示文件名、大小及移除操作。单元可逐文件填写或统一设置。旧版本额外创建的这两类应用实例不再出现在目录中，数据库和文件保留，不自动删除或合并。

### 从文件夹选择设计文件

选择来源项目应用后，直接浏览该应用的文件夹。路径栏支持回到根目录或上级；有读取权限的表单附件通过“文件范围”切换，目录按范围隔离。可以逐个勾选、本页全选，通过目录复选框或右键菜单“选择整个文件夹”。选择目录默认包含全部子目录，无需额外按钮或递归选项。

勾选时只保存目录、排除项与单元规则，不递归列出文件。摘要分别显示已选目录与单独文件数；“仅看已选”按需由后端每页返回最多 50 条文件元数据，可取消单个文件或编辑所属单元。取消目录中的子目录会记录排除规则，重新勾选更深层目录可以恢复该子树。目录选择不受文件名搜索影响。

点击开始后，后端重新校验来源权限、目录版本及显式文件版本，展开目录、过滤 PCF/IDF、排除回收站文件并按文件 ID 去重，然后固定本次任务清单。开始前新加入目录的文件会纳入；入队后新文件不改变该任务。空目录和不含匹配文件的目录自动跳过；全部为空时不创建任务，以中性提示说明。权限、版本或实际文件读取错误仍正常报告。同一单元内同名文件仍需调整单元后提交。

项目资料可先在来源应用的文件中心上传，再从预制深度的“云端上传”中选择；也可以选择独立解析应用已有的设计文件。原始文件继续由来源应用管理。“本地上传”作为补充输入方式保留，PCF/IDF 与可选 XLSX 使用独立拖放上传区，支持查看和移除已选文件。

`/prefab_depth?project_id=5` 中的 5 是结果所在应用的内部编号。页面显示结果应用名称；“来源项目应用”独立选择，可以与结果应用不同。不会以来源编号替换 URL 的操作上下文。

运行需要对应插件 `.run`、`.view` 及应用 `project.view`、`project.edit` 权限。结果预览检查 `.view`、任务所有权和当前应用范围；普通用户查看自己的任务，管理员可查看当前应用内任务。下载使用文件中心的应用权限和固定文件版本。源文件或外部表被替换、回收后，未完成任务会拒绝继续；历史结果使用当时版本保留，不自动重新计算。

复用已有文件仅要求在来源应用有读取权限，不要求来源应用启用预制深度，也不要求来源编辑权限。表单附件继续检查来源表单访问范围；无权读取的文件不会出现在选择器中。任务排队和执行、保存结果前重新校验来源权限及文件版本；撤权或源应用停用会阻止继续。读取文件只在临时工作目录物化，不在目标应用重复创建原始文件记录；结果与可选外部补充表归当前结果应用。

## 启动与升级

安装 `backend/requirements.txt`，前后端配套部署并重启。执行 `python manage.py migrate`，包含应用排序 `pipecloud.0008_project_sort_order` 和文件夹 `erp_platform.0033_file_folders` 等平台迁移；原有文件默认位于根目录。目录来源选择本身不新增迁移或业务表初始化数据。numpy 已显式声明，保留 ERP 的 pandas>=2.2,<3 范围。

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

### 进入解析页面提示结果文件缺失

页面会自动读取历史成功任务。如果数据库仍保存任务和文件版本，但私有存储中的 `result.json` 已丢失，结果预览接口返回 400，并提示“结果文件缺失，请恢复文件备份或重新上传设计文件并重新解析”。成功状态仅表示任务当时已完成，并不保证文件当前仍在磁盘上。

恢复时应使用与数据库对应的 `backend/private_media/` 文件备份；若无可用备份，重新上传设计文件并提交解析。清理开发文件时保留私有存储和数据库备份，仅恢复数据库无法还原文件内容。

## API 与插件服务

相对 `/api/pipecloud/`：

| 操作 | 路径 |
| --- | --- |
| 独立解析上传并排队 | POST `pcf_idf/uploads/?project_id=...` |
| 解析应用可读取的来源文件 | GET `pcf_idf/sources/files/?project_id=结果应用&source_project_id=来源应用` |
| 复用已有文件提交解析 | POST `pcf_idf/runs/?project_id=结果应用` |
| 解析结果分页 | GET `pcf_idf/jobs/<id>/result/?project_id=...` |
| 发布到 PipeCloud 模型索引 | POST `pipecloud/models/publish/?project_id=...`，JSON `{"job_id": 解析任务编号}` |
| 计算默认参数及范围 | GET `prefab_depth/configuration/?project_id=...` |
| 计算上传并排队 | POST `prefab_depth/uploads/?project_id=...` |
| 可读取的来源设计文件 | GET `prefab_depth/sources/files/?project_id=结果应用&source_project_id=来源应用` |
| 复用已有文件提交计算 | POST `prefab_depth/runs/?project_id=结果应用` |
| 计算结果分页 | GET `prefab_depth/jobs/<id>/result/?project_id=...` |

上传为 multipart：`files` 多文件、`units` 为与文件同序的单元名称 JSON 数组、`options` 为 JSON 对象。计算可带 `external` XLSX。分页使用 `sheet`、`offset`、`limit`，每次最多 200 条。任务状态、取消与下载复用 `platform/jobs/`、`platform/files/`。

复用已有文件同样使用 multipart：`source_project_id` 为来源应用编号，`files` 为 JSON 数组 `[{"id": 文件编号, "revision": 文件版本, "unit": "单元名称"}]`，`options` 为计算参数 JSON，可带 `external`。文件列表支持 `search`、`page`（每页 50 个），仅列 PCF/IDF。

解析的 `runs/` 使用同一文件引用格式，`options` 仅接受 `{}`，不接受外部补充表。来源列表接口每次返回最多 50 个，前端按每页 5 个展示；两种任务均在执行时重新检查来源应用、表单权限和文件版本。

## 应用顺序

后台“应用管理”中，管理员拖动手柄即可自动保存全局顺序；手柄支持方向键。首页和其他应用选择器沿用此顺序，普通用户只看到有权限的子集。搜索状态下暂停拖动，避免只提交部分列表。并发修改返回冲突并刷新，失败不保留未保存顺序。API 为 `POST projects/order/`，JSON 包含 `order` 与 `previous_order` 两个完整编号数组。

跨插件只能导入 `plugins.pcf_idf.api`。`parse_files(paths, project_name, options=None, *, units=None)` 返回 schema=1 的 model、sheets；`parsed_result(ctx, job_id)` 读取属于当前应用且可访问的已完成解析结果及文件版本。源事实读取接口 `pcf`、`idf` 仅在 `parser_session()` 内使用，避免解析选项污染。新增语法解析逻辑应放在共享插件，预制规则仍归算法插件。

## 验证

历次接入的测试数量、阶段结果和开发库执行记录见 [历史验收记录](development/records/prefab-depth-validation-2026-12-22.md)。以下保留长期使用的验证入口。

后端纯服务与算法测试：

```powershell
cd backend
.venv/Scripts/python.exe -m unittest plugins.pcf_idf.tests
.venv/Scripts/python.exe -m unittest discover -s plugins/prefab_depth/tests -t .
.venv/Scripts/python.exe -m unittest plugins.pcf_idf.test_process_guard
```

数据库集成测试使用独立 MySQL 测试库，覆盖两个插件的上传、任务、预览、结果范围及 PipeCloud 正式业务路由和模型发布。执行 `manage.py test` 前确认测试库名称，勿指向开发业务库。前端执行 `npm run test:plugins`、`npm run build`，后端执行 `check`、`check_plugin_boundaries` 和插件组合检查。

可选浏览器验收使用 `plugins.prefab_depth.test_browser`：设置 `ERP_BROWSER_URL` 为运行中的 Vite 地址，`ERP_PLAYWRIGHT_MODULE` 为已安装的 playwright/playwright-core 模块路径，`ERP_BROWSER_EXECUTABLE` 为 Chrome/Chromium 可执行文件。测试使用独立测试库及 LiveServer，浏览器请求转发到测试服务，覆盖两个插件的上传、任务、预览、下载、刷新恢复和手机布局。
