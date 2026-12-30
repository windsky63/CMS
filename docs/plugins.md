# 插件开发与协作

平台采用模块化单体：一个仓库、统一构建发布、同一个 MySQL 实例。插件是受信任代码，不是隔离运行第三方代码的沙箱。新增插件需要重新构建、部署和重启。

## 应用功能菜单

平台 `ApplicationFeatures.vue` 统一渲染“应用功能”页的左侧菜单和右侧配置区，默认提供公共表单外链。插件继续通过 `applicationFeatures` 注册应用级配置入口，不直接修改中央页面；现有 `designTabs` 可声明 `featureMenu:true` 和 `icon`，在功能菜单中复用同一组件，声明 `featureMenu:true` 的表单级入口只出现在应用功能中；未声明的入口保留顶部设计页签，避免重复。表单级入口接收 `projectId/active/draft/busy/canDesign`，应用级入口接收 `projectId`，变更通过 `changed/save` 交由宿主处理。可编辑面板须暴露异步 `discard()`，用于菜单切换的公共未保存确认。菜单状态通过 `feature=<注册ID>` 保存在设计页查询参数。

## 当前边界

未保存确认使用公共 `platform/confirmation.js` 的 `useConfirmation()`，在组件 setup 中创建，调用后返回 `Promise<boolean>`。默认文案和样式由根 `ConfirmationHost` 与 `ConfirmDialog` 统一提供，可传 `title/text/confirmText/cancelText/color/icon`。离开前须 `await` 结果；对外暴露的 `discard()` 也统一返回异步布尔值，父页面不得用 Promise 的真假直接判断。取消保留草稿，组件卸载会将其待确认请求解析为 false；刷新/关闭页面的 `beforeunload` 继续使用浏览器系统机制。

插件字段控件的 `base_type/baseType` 支持平台已有的全部字段类型。原 `validator(value)` 契约保持不变；可选 `field_validator(field, value)` 校验需要字段配置的值，`options_validator(control_options)` 验证并规范保存 `control_options`，回调路径须属于插件自身。前端可选 `editorLoad` 注册配置编辑器（`v-model` 为 `control_options`），`displayLoad` 注册只读展示器；默认 `load` 填写组件接收 `field/table/disabled`、`v-model` 并可发出 `busy`。`defaults/defaultOptions/icon` 用于设计面板创建初值与展示，公共页面只根据注册项接入，不导入具体插件组件。复选组和图片等仍复用现有 JSON/附件存储及其权限约束。

日期输入统一使用 `frontend/src/platform/forms/DateInput.vue`；新入口不直接使用原生 `type="date"`、`datetime-local` 或另写日期弹层。默认 `v-model` 为 `YYYY-MM-DD | null`；`mode="datetime"` 配置日期时间，`value-type="iso"` 按本地时区展示并输出 UTC ISO 字符串，否则输出不带时区的本地日期时间，供原有业务入口自行转换。`min`/`max` 控制范围，`disabled`/`readonly` 禁止修改，`clearable` 默认开启，其他输入框属性透传。直接嵌入或多选日历使用同目录 `DateCalendar.vue`，通过 `multiple`、`highlightedDates` 与范围参数扩展；旧排程 `ScheduleCalendar` 仅作为兼容包装。日期字段仍由服务端校验。

文件导入与上传入口复用 `frontend/src/platform/files/FileUpload.vue`，统一拖拽框、加号选择按钮与已选文件列表。`v-model` 在单选时为 `File | null`，多选时为 `File[]`；通过 `label`、`title`、`hint`、`accept`、`multiple`、`disabled` 配置入口，`maxFileBytes=0` 表示组件不额外限制大小。多选默认追加并去重，`append=false` 切换为重新选择时替换列表；`file` 插槽可追加每个文件的业务控件，根元素 class 可用于局部布局。服务端继续校验文件和权限。`DesignFileUpload.vue` 仅封装设计文件默认格式和 1 GiB 限制；新入口直接复用公共组件，不复制上传框样式。

看板公开 `plugins.dashboard.api.provision_board(project, page_id, widgets, version=1)`，仅供可信插件初始化使用：按页面前缀及种子版本追加默认组件，不覆盖已有组件，并保留应用总数上限。升级不恢复用户删除的旧指标，容量已满时不覆盖用户内容。调用方负责在同一事务中创建页面及记录初始化审计；用户查询、编辑、明细和恢复继续使用授权接口。PipeCloud 使用此契约配置施工看板。

插件可声明后端 `dashboard_panels={'插件ID.组件名':'plugins.<id>.module.authorize'}`；回调接收 Context 与组件 options，必须检查应用功能、资源权限并校验选项。前端 `dashboardPanels` 注册同名 id、title、load，按需提供 defaultOptions 和 editorLoad。运行组件接收 projectId/options，属性编辑组件使用 v-model。核心通过注册表加载，插件间不直接导入私有组件。插件停用或权限撤销时显示组件不可用提示。预检验证回调路径及可调用性。

`Plugin.singleton_application=True` 声明插件仅使用自带的默认应用，必须同时声明 `default_application`。平台不将其列入可创建类型，拒绝创建额外实例及删除请求，目录返回 `can_delete=false`；默认应用随插件启停显示或隐藏，既有数据保留。PCF/IDF 和预制深度使用此契约，旧版本额外实例仅从目录隐藏。

预制深度与共享解析接入见 [使用和维护说明](prefab-depth.md)：`pcf_idf` 1.3.2 提供独立解析应用与共享解析服务，`prefab_depth` 1.2.2 提供可选择项目应用已有文件的计算工作台。PipeCloud 已删除旧兼容接口，解析上传与预览直接使用共享插件，模型发布由 PipeCloud 自身负责。两个业务插件均声明解析依赖。应用管理拖拽顺序通过 `pipecloud.0008_project_sort_order` 持久化；来源文件只读复用并检查来源应用及表单权限。

| 模块 | 所有者目录 | 负责内容 |
| --- | --- | --- |
| 平台 | backend/platform_core、frontend/src/platform | 插件清单、依赖排序、权限汇总、事件、前端扩展点 |
| 表单与应用基础 | backend/pipecloud、frontend/src/views/Application.vue、TableBuilder | 用户、应用范围、表单字段/数据、菜单、动态物理表 |
| approval | plugins/approval | 流程定义与流转服务、API、设计页签、待办 |
| listing | plugins/listing | 表单展示配置API、视图设计、表单设置 |
| dashboard | plugins/dashboard | 看板API、权限服务、看板页面 |
| assistant | plugins/assistant | AI接口、知识检索、工具调用、AI页面；依赖dashboard公开能力 |
| pipecloud | plugins/pipecloud | 管道施工表单角色、绑定、业务隔离与施工操作，依赖 listing，范围见 docs/pipecloud-integration.md |
| notifications | plugins/notifications | 审批事件订阅、独立消息表/迁移、个人消息API、首页消息组件；依赖approval |

目录表中的 plugins 分别位于 backend/ 和 frontend/src/ 下。旧 pipecloud 模型及迁移仍由原 Django app 管理，禁止直接改变 app_label、表名、历史迁移。代码分离不自动迁移存量数据；未来若迁移模型归属须另做状态迁移和数据升级方案。

已删除助手、审批和看板的旧页面与 Python 转发模块，以及基座视图对看板和列表插件的反向导入。PipeCloud 2.0 已移除重复的私有项目与任务接口，迁移对应关系见[接入说明](pipecloud-integration.md)。新代码引用所属插件的正式实现，避免再添加兼容导入。插件不得直接修改其他插件的数据；通过其服务接口协作，核心表单写入始终调用已有业务表服务。

### 公共批量新增与更新

`pipecloud.services.business_tables.create_rows(project, table_id, payloads)` 接受同表 1 至 500 条新增记录，单条格式为 `{schemaRevision, values}`。`update_rows(project, table_id, payloads)` 接受 `{id, revision, schemaRevision, values}`，其中 values 是部分字段补丁。两者通过当前 `record_context.mutation(actor, project, source)` 校验权限及业务规则，维护关联、物理表镜像、元数据、审计和事件，返回按输入顺序排列的记录模型及其真实主键、版本与审计凭据。批量失败整体回滚，可嵌套在更大的应用事务中。

批量更新只对唯一键和关联键保持不变的记录采用集合更新；涉及键变更、重复修改同一记录、未声明批量安全的钩子时回退到逐条写入，保持原版本冲突、引用保护和顺序语义。审批锁、业务状态、附件及更新前后审计仍逐项验证。`platform_core.data.batch` 统一承接公开批量入口，按输入顺序处理连续新增/更新组；主子表保存保持删除与写入的原始顺序。单条写入继续使用现有接口。

插件 `record_hooks` 中的校验函数，只有确认其不依赖本批前序记录写入、不在校验时修改数据库，才可显式声明 `validate.batch_safe = True`。任何已启用钩子未声明时，公共批量接口自动回退到事务内逐条 `save_row`，保持现有校验语义；不得为了启用批量而跳过钩子。

只读钩子还可提供 `validate.prepare_tables(project, owned_tables)` 上下文管理器。公共写入准备服务在按应用 ID 排序获得所有者写锁后调用它，用于单事务内预取插件绑定配置；异常和正常退出均恢复上下文。共享表不加入本应用的结构快照，仍实时检查共享授权；准备上下文不得缓存用户权限。未声明批量安全的钩子不使用该准备能力，规则读取保持当前态。

MySQL 批量插入不保证返回各条自增 ID，服务在表所有者的应用写锁下读取数据库实际分配的记录，通过唯一标识恢复输入顺序，不推算连续 ID。规则配置仅在持有应用写锁的准备上下文内复用，权限和用户授权不缓存。跨请求不得保留配置快照。

`platform_core.events.publish_many(event, payloads)` 接受 1 至 500 个事件载荷，不返回事件 ID。无订阅者时批量保存事件；有订阅者时使用原逐事件发布、事务提交后投递及重试机制。`publish` 的单事件返回值保持不变，禁用订阅者的历史投递积压不会被清除。

### 公共批量文件读取

`platform_core.files.get_many(ctx, file_ids, write=False, include_deleted=False)` 返回以文件 ID 为键的 StoredFile 模型字典，并预取版本。全部文件逐项检查存在性、回收站及访问边界；同一调用中复用同应用/表单的授权结果，下一调用重新检查。缺失或无权文件导致整次失败，不返回部分可见集合。使用预取版本时迭代 `item.versions.all()`，避免在循环中重新执行 `versions.get()`。

列表权限批读通过现有 `grants_by_project`、`allowed_codes` 及应用隔离的层级缓存完成，快照仅在当前读取操作内使用，不能保存在跨请求单例中。审批、通知、开放接口及文件服务继续各自维护状态流转和事务，不使用一个任意表名/SQL 的通用执行入口。

### 新建表单与记录侧栏

应用的“新建表单”弹窗提供“新建、模板、导入”。插件通过 `formImporters:[{id:'插件ID.入口',title:'导入',description:'说明',icon:'mdi图标',permissions:['权限代码'],load:()=>import('./组件.vue')}]` 注册导入入口；平台校验 ID、加载器和权限列表，仅显示已启用并满足权限的入口。组件接收 `projectId`，通过 `busy` 事件阻止任务提交中关闭，通过 `created(tableId)` 进入新表单设计。列表插件的 Excel 导入采用该契约，不再注册设计页签。

表单字段按设计器拖拽后的顺序保存，`layout:{span:12|6|4|3,start_row?:boolean}` 分别表示整行、半行、三分之一行、四分之一行及显式换行，后端验证枚举及数据类型。未配置的历史字段保持原设计器每行两个字段，不统一改为整行。拖到字段左右侧可插入同一行并均分宽度，拖到上下边缘可另起一行；拖动预览不修改草稿，松手后才应用。新增、编辑、查看记录使用右侧面板和同一套布局，手机自动改为逐字段整行排列。布局存放于原字段 JSON 中，不改动物理业务表，不需要数据库迁移；模板复制保留布局。

同排两个字段之间提供交换位置按钮，保留各位置的宽度和换行设置，字段的必填、唯一性、关联及控件配置随字段保留。拖动只显示落点和布局预览，不再弹出文字提示。

### 集中系统设置

CMS 账号菜单的“系统设置”进入 `/settings`，统一设置界面语言、前台/后台主题、后台跟随前台和悬浮提示。主题仅保留明亮、灰色、深色，后台默认跟随前台；此前保存的管理灰、管理深色分别归一为灰色、深色。首页的应用与快捷入口、消息中心均可点击放大镜即时搜索。收起搜索框后，图标上的圆点表示筛选仍然生效，清空关键词可恢复全部结果。普通登录用户可调整本浏览器偏好，无需管理员权限；这些偏好不改变业务权限。

插件通过前端清单 `settingsPanels` 注册分区：`id` 必须以插件 ID 加 `.` 开头，`load` 为异步组件加载器，可提供 `reset` 恢复默认函数及 `applicationPlugin` 限定可访问的应用类型。公共页面仅加载已启用且适用的分区，不直接导入插件实现。`/settings` 是保留路由。

多语言由基础平台统一管理，语言设置在未启用 PipeCloud 时仍可使用。语言偏好保存到 `erp.language`，首次读取时迁移并移除旧 `pipecloud.language`；Vuetify 组件语言与基础导航、账号菜单使用同一语言实例。PipeCloud 分区只保留侧栏折叠、首页组件、业务看板和导航偏好，标题为“PipeCloud”；通过「首页组件」「业务看板」「业务导航」三个页签切换。组件支持单项或整组切换。旧系统设置页、路由及重复入口完全删除，不保留重定向。主题与悬浮提示沿用原本地存储键。前后端插件版本须配套部署，本次界面调整无新增数据库迁移。

### 应用菜单删除

`DELETE projects/<id>/application/` 接收 `node_id`、菜单 `revision`；删除表单时另带 `table_revision`。后端要求 `form.design`，表单额外要求 `form.delete`；仅允许所属应用删除，复用业务表的版本、关联、流程及文件保护。空分组可删除，非空分组必须先移出子节点。

插件通过后端 `menu_node_handlers` 注册本插件节点类型，描述含 `permission` 和所属插件的 `delete` 回调路径。删除和普通菜单 PATCH 都检查该权限并在项目锁及同一事务内执行清理，避免通过直接替换菜单绕过保护。看板 1.4.1 注册 `dashboard` 节点：需要 `dashboard.edit`，清除该页面的图表配置并写配置审计，不修改来源表单记录。无需新增数据库迁移。

### 登录和会话

账号功能及同一用户的多设备登录、退出和密码修改行为见 [账号与登录会话](application-access.md#sessions)。当前允许独立会话并行登录，不因新登录而踢出其他设备。

基座无需启用任何插件即可登录、管理应用和写入普通表单。相对于 `/api/pipecloud/` 的路径如下。

| 操作 | 请求 |
| --- | --- |
| 获取 CSRF 令牌 | `GET accounts/csrf/` |
| 查询登录状态 | `GET accounts/session/` |
| 登录 | `POST accounts/session/`，JSON 中传 `username` 和 `password` |
| 退出 | `DELETE accounts/session/` |

前端通过 `services/authState.js` 管理会话，公共 HTTP 封装负责为写操作获取 CSRF 令牌。登录会轮换令牌。助手插件 2.0.0 删除了 `assistant/dashboard-session/` 和 `assistant/csrf/`，前后端需要同时升级。独立插件组合检查覆盖这两条旧路由的移除和新路由的可用性。

### 应用范围和公共表单接口

- 路由中的应用编号和查询参数 `project_id` 必须一致。查询参数只允许一个正整数。请求体内的目标应用编号可用于共享授权，不作为当前操作应用。由 `platform_core.context.request_project` 解析并在请求内复用。
- 停用插件后，其默认应用和其他实例暂不可访问。应用原有表单、授权与任务保留，重新启用后再按当前角色和授权校验。所属应用或消费应用停用时，跨应用授权暂停生效。
- 普通表单和插件新增的表单操作共用 `platform_core.form_api.form_api` 装饰器。处理函数接收请求、已校验的应用和 JSON 对象。业务服务负责具体写入规则。自定义权限也要在插件清单声明 `permission_rules`。
- AI 建表确认由助手插件 2.0.0 注册，路径仍是 `business-tables/apply-proposal/`。确认时重新检查草稿归属、`form.ai` 和 `form.design`，不要求新增记录权限。

## 创建和接入

执行 `python scripts/create_plugin.py example_feature` 会创建前后端插件清单、设计页签、文本控件及后端校验示例、权限、带应用范围校验的接口、服务层、公开api.py和测试。增加 `--with-models` 同时生成独立AppConfig、模型及迁移目录。随后执行 `python backend/manage.py makemigrations erp_example_feature` 并检查生成迁移。注册模型通过manifest.django_app自动完成，无需修改中央INSTALLED_APPS。生成器拒绝覆盖已有目录和平台保留标识。带 `--with-data-pack` 的模板会核实应用归属，按入口的 `project_id` 打开对应表单，支持同一插件创建多个应用。

后端 manifest.py 导出 Plugin：id、version、api_version、requires、dependency_versions、permissions、urls、setup、permission_rules、django_app、field_controls及配置版本信息。平台API版本为整数1；插件版本使用三个非负整数组成的语义版本；requires声明插件ID，dependency_versions可填写 `>=1.0.0,<2.0.0`，支持逗号连接的 `>= <= > < ==` 范围。启动拒绝缺失依赖、循环依赖、重复ID、与核心冲突的权限、重复权限规则和不兼容版本。发布接口发生不兼容变化必须升级主版本并同步调用方。

permission_rules 为 `(路径前缀, 方法元组, 权限码)` 元组列表；中间件使用最长前缀匹配。视图/服务仍须验证实际资源归属、用户权限和当前任务，不得只依赖注册声明或前端隐藏按钮。新插件视图可参考 listing 的权限、应用范围和版本冲突处理。

新增数据库模型使用独立 AppConfig、唯一app label、独立migrations，在django_app声明。模型应用始终安装，功能停用不删除表。功能基础配置仍用backend/initial_data版本化JSON，不能把本机自增ID放入配置。历史pipecloud模型不在本次拆分中改变数据库归属。

前端manifest.js导出id、version、apiVersion、requires、routes、designTabs、homePanels、recordActions、fieldControls。前后端ID、版本、依赖和控件清单必须一致；构建前自动生成public/plugin-contracts.json并复制到dist，部署预检读取实际dist清单。浏览器发现资源与后端不匹配会进入明确的错误页面，不静默隐藏缺失功能。

设计页签接收projectId、tableId、active、draft、busy、canDesign，可触发save。记录操作组件接收projectId、table、record，可触发changed；通过permission声明按钮权限，后端仍须校验。字段控件以`插件ID.控件名`命名，声明baseType和load；后端field_controls声明一致的base_type和validator路径。控件只扩展已有text/number/date/boolean的显示和校验，不隐式创建新物理数据库类型。记录写入先执行基础类型校验，再执行插件校验，再验证规范化结果。使用控件的表单存在时禁止停用该插件。

所有界面扩展通过异步加载和错误边界承载，单个插件渲染失败显示重试提示，避免拖垮其他界面。组件有未保存内容时通过defineExpose导出discard()，由外壳处理切换确认。修改服务端数据使用现有requestJson/postJson。

## 启用、停用和事件

默认启用所有发现的插件；部署可固定ERP_ENABLED_PLUGINS，或使用受审计的部署状态文件。优先级是固定settings配置、ERP_PLUGIN_STATE_FILE指定文件（默认backend/.plugin-state.json）、默认全量启用。文件不进Git。运行期间不热切换；应用后必须重启所有Web和工作进程。停用后不显示对应页签、不允许进入插件路由、后端不注册对应API；模型和历史数据保留。

管理员从后台“插件管理”选择期望启用项并生成变更计划。预检校验依赖及版本、构建清单、迁移、控件使用、在途审批、未投递事件以及配置版本。缺少依赖、存在未升级配置、进行中的审批或目标订阅者有待投递/失败事件时拒绝变更。计划记录操作者、代码清单指纹和基线配置；代码或配置发生变化需重新生成计划，防止应用过期计划。

审批在同一业务事务中写入approval.changed事件及每订阅者投递记录，携带提交时的通知快照。业务回滚时事件也回滚。提交后立即尝试投递；失败或进程退出后，由持久化工作进程继续处理。每个投递用数据库行锁串行化；失败按指数退避，最多8次后进入dead队列。每次尝试和手工重排保留记录。通知使用唯一键保证幂等。

这是至少一次投递机制：同一MySQL事务内的接收方写入与投递完成一起提交；对外部邮件/HTTP仍须使用幂等键，不能承诺跨外部系统恰好一次。关键跨模块业务写入应同步调用公开服务接口。订阅者代码不得偷偷发送不可撤回的外部副作用而不实现幂等。

从仓库根目录运行（把示例中的“计划编号”等占位文字替换为实际值）：

```powershell
python backend/manage.py migrate
cd frontend
npm ci
npm run test:plugins
npm run build
cd ..
python backend/manage.py check_plugin_boundaries
python backend/manage.py pluginctl
# 管理员在页面生成计划后，部署人员进入维护窗口：停止业务写入并停掉事件worker。
python backend/manage.py pluginctl --apply 计划编号
# 重启所有Web进程和worker；多实例部署须分发同一代码、前端产物和状态文件。
python backend/manage.py process_events --watch
```

应用计划受MySQL部署锁保护，文件原子替换；进程中途退出留下applying状态时可重新执行同一计划恢复。维护窗口是必须条件，不能在流量持续写入时应用计划。固定ERP_ENABLED_PLUGINS的部署拒绝通过状态文件应用，须由部署配置系统统一发布。

开发脚本start-dev.cmd会做source-only诊断并启动后端、前端及事件工作进程三个终端；正式计划始终要求已构建前端。生产环境需用进程管理器守护`process_events --watch`。插件管理页顶部的「运行与维护」展示心跳（90秒无更新显示过期）、队列数量和最近失败记录。排错可执行`process_events`单轮处理、`process_events --retry-dead`重新排队；也保留rebuild_notifications幂等补偿命令。每次失败/成功尝试以及手工重新排队保留记录，重新排队记录操作系统账号。失败事件不会自动删除，升级时移除仍有积压的订阅接口会被预检拦截。

完成事件的保留策略由部署方确定。可先运行`prune_events --days 90`只预览，检查备份与业务保留要求后再由运维人员运行`prune_events --days 90 --apply`。清理只针对过期且没有pending/dead投递的事件，分批处理并写操作审计；不得用这个命令清除未解决的失败队列。

## 配置升级与回退

平台提供按应用隔离的PluginConfiguration：配置values、config_version、revision。接口为`/api/pipecloud/platform/plugins/<id>/configuration/?project_id=...`，GET需project.view，PATCH需project.view与project.edit，并携带revision、version、values。每次写入和升级保存前后快照与操作者。配置只保存非敏感偏好，密钥继续使用环境变量。

manifest可声明config_defaults、config_version、config_validator及config_upgrades（旧版本字符串到转换函数路径）。转换函数是纯数据转换，不能执行外部副作用或自行写业务数据。已有配置版本不符时拒绝保存与部署预检；升级不隐式执行：

```powershell
python backend/manage.py upgrade_plugin_config 插件ID --project 应用ID --actor 管理员ID
# 检查预览结果与备份后才执行：
python backend/manage.py upgrade_plugin_config 插件ID --project 应用ID --actor 管理员ID --apply
```

预览不写入；应用升级带事务和审计，重复执行不重复转换。配置禁止隐式降级。数据库结构升级仍使用独立Django迁移，需验证空库、已有库及重复执行。回退前备份数据库和状态文件，恢复兼容的代码/构建与配置，创建新计划重新预检；已被替代的旧计划不能直接重放。不自动逆转不可逆数据库迁移，也不通过卸载删除业务数据。上线前需约定队列/审计保留期限和备份策略，不能任意清空未完成事件。

## 团队协作与验证

每个插件指定负责人；公共注册接口、应用外壳和核心表单服务由平台维护者审阅。CODEOWNERS目前默认平台负责人为仓库所有者windsky63，团队成员加入后按插件目录覆盖负责人。接口变化先写契约，再同步使用方；插件内测试和迁移跟随插件提交。共享文件不要由多人同时改，独立任务分支通过PR合并。

修改已发布插件的运行代码时，前后端manifest版本都必须提升并保持一致。`python scripts/check_plugin_versions.py --base origin/main`检查已有插件版本，CI使用PR目标提交或推送前提交作为基线；新增插件按初始版本接入。测试/文档变动不强制提升运行版本，数据库迁移仍需单独审阅。版本号用于阻止新后端配旧前端资源，不能把不同代码以同一个插件版本反复发布。

验证命令：`python backend/manage.py test pipecloud platform_core plugins --noinput`、`check_plugin_boundaries`、`makemigrations --check --dry-run`、`python scripts/check_plugin_combinations.py`；前端npm ci、npm run test:plugins、npm run build；构建后执行pluginctl。测试使用独立MySQL库，覆盖事务回滚、事件恢复/失败重试、并发worker、配置升级、管理权限、计划应用恢复及过期拦截。组合脚本在独立Django进程中验证真实路由启停；当前6个插件有27种合法组合。前端验证所有依赖组合和契约冲突。GitHub Actions覆盖这些检查、空库及重复迁移/初始化；真实GitHub运行结果需推送后验收。

边界检查禁止未声明跨插件导入和引用其他插件私有模块，公开服务位于api.py并维护版本；它是协作静态检查，不是恶意代码安全沙箱。运行时数据权限仍由每个API和服务校验。任意第三方插件市场、进程内热卸载、微服务独立发布不属于此模块化单体架构。

后续新增采购、库存等功能按同一插件模板开发。当前系统没有这些业务模块，本次未预造采购/库存业务表或数据。

插件后台导航可声明 `managementLinks:[{id:'插件ID.标识',title:'名称',to:'/management/独立路径',icon:'mdi-图标',adminOnly:true}]`，目标路径必须由该插件 `routes` 声明。平台只展示已启用插件的入口，并根据 `adminOnly` 过滤系统管理员可见项；后端仍须独立校验管理权限。`open_api` 使用此契约接入永久/临时密钥管理，独立密钥鉴权、只读数据接口和迁移说明见[开放接口](backend-api.md)。

## 表单共享与 PipeCloud 接入

公共文件存储、附件引用及版本服务见[公共文件服务](platform-files.md)。插件通过公开服务携带实际用户和应用上下文调用，不自行拼接文件路径或绕过下载权限。

后台任务通过清单 `job_handlers` 注册及公共 `jobs.enqueue` 提交，进度、取消、租约与调度说明见[公共任务中心](platform-jobs.md)。当前使用 MySQL，未来队列替换不改变插件提交接口。

必须按项目隔离的业务表单可通过清单 `private_forms='plugins.<id>.<module>.<provider>'` 声明；提供函数返回私有业务表单 ID 的 QuerySet 或可迭代对象。平台在表单目录、解析和共享授权时统一排除其他应用的访问，旧授权不会绕过此约束，所属应用仍可撤销旧授权。该约束也适用于插件停用后保留的数据，不提供额外权限配置开关。未声明私有归属的普通基础资料表单继续沿用既有只读/读写共享机制。

组织、人员字段与字典复用 `platform_core.directory`，成员资格仍来自原有应用角色；表单和共享使用方的归属规则见[组织与字典](platform-directory.md)。公共管理页面统一位于后台管理，旧入口链接跳转兼容。

表单默认应用隔离；跨应用访问由 platform_core.form_access 的显式 read/write 授权控制，结构由所属应用维护。插件读取使用 accessible/resolve，记录写入复用 business_tables.save_row；不能删除应用范围过滤来实现共享。PipeCloud 的来源、绑定、共享及迁移范围见[接入说明](pipecloud-integration.md)。

插件可用 `default_application={"name":"展示名称","entry":"/插件ID"}` 声明默认应用。平台通过插件 ID 保证创建幂等，启用部署或首次加载应用目录时补齐；停用隐藏入口并保留数据。应用列表返回 `entry_path`，首页统一按该字段进入插件界面。前端路由可声明 children，继承父级插件启停守卫，并校验子路由对平台保留路径的覆盖及重复注册。

应用注册由 `platform_core.applications` 统一管理。默认应用与追加实例都返回带 `project_id` 的业务入口。应用权限可声明为 `application_permissions=('example.view', 'form.view')`，权限码限平台及本插件。平台按实际应用合并用户的多个角色，满足 `project.view` 和全部声明权限才返回业务入口。未获业务入口的成员仍按原角色使用 CMS 表单。普通应用的资料修改仍限系统管理员。声明此权限元组的插件应用允许同时具备 `project.edit` 的业务成员修改应用名称和开始日期，不能变更类型或删除应用。

插件业务入口使用 `Context.from_request(request, None, plugin_id='example')`，非 HTTP 场景使用 `require_application(project, actor, 'example')` 核实归属。前端应用外壳调用 `providePluginApplication()`，子页面用 `useApplication()` 取得 `app` 和 `hasPermission`。应用管理弹窗通过 `erpApps` 的 `createFor(pluginId)` 与 `edit(app)` 调用。

应用私有表单在绑定前使用 `platform_core.form_access.resolve_private` 排除其他应用的表单和仍有共享授权的表单。自定义初始化器可用 `platform_core.data_packs.form_order` 校验角色依赖并排序。

需要自动创建标准表单的插件声明 `application_initializer`（插件目录中的函数路径）及正整数 `application_init_version`。函数只补齐缺失内容，通过 CMS 建表服务执行；已有绑定、数据和结构升级须按明确方案处理。平台以会话锁防止并发初始化，成功后保存版本；失败保留进度以便重试。MySQL DDL 在事务外执行，部署初始化位于状态文件切换之前。

## 应用配置与公共帮助扩展

前端 `designTabs` 默认针对当前表单。应用级配置可声明 `scope:'application'`、`applicationPlugin:'自身插件ID'`、`permissions:['已注册权限代码']`，平台只在当前应用已启用该功能并满足权限时显示；组件接收 `projectId`、`designOnly`，不应自行切换到其他应用。入口过滤不能代替后端授权。PipeCloud 的业务表单绑定使用此契约；普通业务功能保留独立业务入口。

## 应用可选功能

后端插件可声明 `application_extension={name,entry,permission}`，沿用 `application_initializer` 和 `application_init_version`，通过公共 `ApplicationPlugin` 登记启用关系。它与默认应用类型互斥，停用扩展不隐藏普通宿主应用。前端 `applicationFeatures` 声明带插件前缀的 `id`、标题和配置组件 `load`，接入应用设计的“应用功能”。应用元数据用 `enabled_plugins` 和 `plugin_entries` 表示能力，宿主入口仍为普通应用入口。

公共接口 `GET projects/<id>/plugins/` 查询能力，`POST projects/<id>/plugins/<plugin_id>/enable/` 显式启用或升级。读取目录及全局安装不得隐式转换扩展业务数据；已有初始化版本大于零时保留启用关系，以 `update_available` 提示需要升级。PipeCloud 从 2.2.0 开始使用此契约，按需启用后增量编排业务表单分组。

公共助手通过 `toolbarPanels:[{id:'唯一ID',load:()=>import('./HeaderAssistant.vue')}]` 注册Header按钮与侧边面板，组件按插件启停加载，不向中央页面增加插件分支。引导式教程由独立 `tutorials` 插件通过 `toolbarPanels` 注册，覆盖基础平台和已启用的业务插件。公共按钮 `platform/help/Tutorials.vue` 只发送 `erp:tutorial-open` 事件（可选 `detail.pluginId`），停用教程插件后隐藏。页面用稳定的 `data-tour` 属性提供定位点；教程每步仅提示一个动作，通过真实点击、输入、结果区域及成功请求事件确认进度。公共请求层在成功返回后发布 `erp:request-success`，事件仅含 `{path,method}`，不含请求体、响应体或凭据；不能据此替代后端授权。旧 `helpTopics` 元数据契约保留兼容，当前交互课程维护在教程插件中，详见 [引导式教程](tutorials.md)。公共助手仍携带实际应用上下文并复用CMS会话。

预览或教程可通过公共 `platform/requestTransport.js` 的 `installRequestTransport(handler)` 接管 JSON、表单及 Blob 请求，调用返回的清理函数恢复正常传输。预览必须完整接管请求，未支持的操作应明确失败，不得回退到业务写入。插件可用 `registerPreviewState([ref...])` 登记需要在退出时恢复的界面偏好；延迟加载的状态同样会被保存。`discardPreviewChanges(action)` 仅用于用户明确退出临时预览时放弃临时草稿，真实业务页面的离开检查必须先于安装预览执行。

JSON 请求只在收到有效响应时派发成功事件。HTTP 204、205、HEAD 允许空响应，其他确实允许空正文的 JSON 接口需要明确传入 `allowEmpty: true`。提交结果未知时检查异常的 `uncertain` 属性，不自动重发。读取错误可使用 `platform/LoadFailure.vue` 并传入只读的 `retry` 函数。没有局部反馈的用户操作可使用 `platform/feedback.js` 的 `showNotice(type, text, detail)`，同一次操作只选一个展示位置。

内部请求可通过响应头 `X-Request-ID` 关联操作日志中的 `detail.request_id`。现有写操作审计范围不变，失败记录提供分类原因 `failure_reason`。批量上传记录 `file_count` 和最多 100 个文件基本名，不记录文件内容或原始响应。任务异常细节保留在服务端，客户端可凭任务编号排查。

公共 `platform/previewNavigation.js` 提供 `savePreviewReturnPath/readPreviewReturnPath/clearPreviewReturnPath` 管理仅限站内的返回地址，首次路由导航通过 `consumePreviewReturnPath` 消费刷新恢复信息。教程使用插件自己的内部中转路由卸载业务组件后再切换传输，清理完成立即返回原地址；不修改中央页面的渲染机制。

表单查询、批量维护及业务规则设计的服务与界面约定见[平台易用性](platform-usability.md)。`batch-delete/`（POST）与 `capabilities/`（GET）位于公共 `platform/data/tables/<id>/` 下。个人常用查询功能与 `views/` 接口已移除；批量变更必须携带记录及结构版本，不能直接改写JSON字段跳过公共服务。

<a id="data-packs"></a>

## 插件声明式数据包

清单指定 `data_pack='v1.json'`、default_application 和 application_init_version=1；文件放在 `backend/initial_data/<plugin_id>/v1.json`。平台沿用默认应用初始化的 MySQL 会话锁和版本记录，在 DDL 外层事务外执行，成功才推进 initialized_version。路径只允许插件自身目录下的 vN.json，不接受任意文件路径。版本号、文件名和 application_init_version 一致。

```json
{
  "version": 1,
  "forms": [
    {"role":"orders","name":"订单","fields":[{"key":"code","label":"单号","type":"text","required":true,"unique":true}]},
    {"role":"lines","name":"明细","fields":[{"key":"code","label":"行号","type":"text","required":true,"unique":true},{"key":"order","label":"订单","type":"text","reference":{"role":"orders","field":"code"}}]}
  ],
  "menu": ["orders", "lines"],
  "roles": [{"key":"reader","name":"读者","permissions":["project.view","form.view"]}]
}
```

表单按 role 建立稳定绑定，不使用本机自增 ID；关联使用角色依赖排序，缺失或循环在建表前拒绝。表单实际创建仍经现有字段/动态表服务。插件通过 `platform_core.data_packs.binding(project, plugin_id, role)` 获取实际表单，读写继续携带实际用户 DataContext 校验权限。

重复执行不覆盖用户表名、扩展字段、菜单或角色权限。角色模板保存为 `<plugin_id>:<key>` 的稳定角色名，不自动给用户分配权限。description/title_field 只用于首次展示初始化。已有同名且结构兼容的表单可接管绑定；同名异构拒绝。失败前已创建的表单和绑定保留，下次继续补齐。

版本升级可追加新角色/新表单，但已有表单结构不匹配时明确失败，不静默改型、删列或回填；先通过明确升级方案完成实际结构，再提高数据包初始化版本。这是初始化版本与结构升级的协调机制，不把初始化器当通用数据库迁移引擎。数据包目前不写入业务记录、字典基础值或任意脚本，旧 PipeCloud 专用初始化保持兼容。

脚手架：`python scripts/create_plugin.py example --with-data-pack`，生成配对清单、数据包和应用入口组件，入口找到默认应用后进入通用表单应用。可结合 --with-models，但业务表优先声明数据包。生成后需迁移、构建并执行 pluginctl，不会在当前部署里自动启用或发布新插件。

新增迁移 erp_platform.0014 创建 PackFormBinding，保留原模型归属。后端覆盖循环、关系顺序、重复初始化、结构冲突、用户配置保留、失败恢复、初始化版本及生成清单有效性。`platform_core.test_scaffold_browser` 已实际调用生成器，装载生成的后端清单和前端文件，验证重复启用仅一份绑定/菜单，浏览器从首页进入生成入口、跳转应用并保存记录，再调用生成的真实业务API。测试插件使用独立MySQL及临时目录，结束后移除生成文件，不残留示例插件。


### 表单设计保护契约

后端 `Plugin.form_design_policy` 可声明插件自身的回调路径。回调接收表单 ID 列表，一次返回 `{table_id: {schema_locked, behavior_locked, delete_locked, owner}}`。平台通过注册契约调用，不导入具体业务插件；查询目录时批量加载策略，响应中的 `design_policy` 用于界面提示及禁用相应设计行为。

`schema_locked` 保护字段集合及所有非展示属性，允许字段标签、布局和排列调整；`behavior_locked` 禁止通用业务规则更改；`delete_locked` 禁止直接删表。保存定义、通用结构升级提议与执行、业务规则写入和删除均重新验证，不能只靠前端隐藏。策略使用已发现插件声明，以保护停用后保留的业务契约。插件正式结构升级须使用明确、受权限及版本约束的专用服务，不开放来自请求体的绕过标志。

## 记录详情扩展

设计入口可通过 `designTabs[].visibleFor(table)` 根据当前表单决定是否显示，未选择表单时参数可能为空。菜单与旧页签链接共用该判断，服务端仍独立校验设计权限与插件保护策略。

前端清单的可选 recordTools 异步加载器由平台按插件启用状态挂载。详情传入 table、row、heading，设计器传入 design、table、disabled，载入草稿通过 restore 事件交回原有撤销栈。列表插件的草稿接口为 GET/POST `projects/<project_id>/forms/<table_id>/draft/`，评论接口为 GET/POST `projects/<project_id>/forms/<table_id>/rows/<row_id>/comments/`。升级时执行 Django migrate 应用 erp_listing.0002_comments_and_drafts，新增个人草稿、评论两张表，保留原有业务数据。

## 读取权限与插件复用边界

`platform_core.role_access.permission_read()` 将授权结果限定在当前读取操作内，按账号和应用区分。嵌套的只读校验可复用同一份授权。不要保存到进程全局、用户模型或任务载荷中。权限变化、写入和任务分批提交后应重新校验。行为权限必须和同一角色的应用、层级、表单范围一起判断。选择跨应用表单时还要检查共享模式。

消息列表按 200 条分组，审批消息调用审批插件 1.6.1 的公开接口 `visible_notification_ids`，记录消息核对表单和活动记录，任务消息使用任务自身授权。标记已读时重新核对可见性。

前端平台的 `useAsyncResource` 负责独立读取的加载状态、取消、错误和手动重试。插件提供实际读取函数、数据处理、项目切换清理和业务提示。写操作不得自动重试。插件之间通过公开契约和清单声明的依赖协作。
