# 插件开发与协作

平台采用模块化单体：一个仓库、统一构建发布、同一个 MySQL 实例。插件是受信任代码，不是隔离运行第三方代码的沙箱。新增插件需要重新构建、部署和重启。

## 当前边界

预制深度与共享解析接入见 [使用和维护说明](prefab-depth.md)：`pcf_idf` 1.1.0 提供统一解析与文件任务服务，`prefab_depth` 1.1.0 提供可选择项目应用已有文件的计算工作台，PipeCloud 3.0.0 删除旧兼容接口，解析上传与预览直接使用共享插件，模型发布由 PipeCloud 自身负责。两个业务插件均声明解析依赖。应用管理拖拽顺序通过 `pipecloud.0008_project_sort_order` 持久化；来源文件只读复用并检查来源应用及表单权限。

| 模块 | 所有者目录 | 负责内容 |
| --- | --- | --- |
| 平台 | backend/platform_core、frontend/src/platform | 插件清单、依赖排序、权限汇总、事件、前端扩展点 |
| 表单与应用基础 | backend/pipecloud、frontend/src/views/Application.vue、TableBuilder | 用户、应用范围、表单字段/数据、菜单、动态物理表 |
| approval | plugins/approval | 流程定义与流转服务、API、设计页签、待办 |
| listing | plugins/listing | 表单展示配置API、列表设计、表单设置 |
| dashboard | plugins/dashboard | 看板API、权限服务、看板页面 |
| assistant | plugins/assistant | AI接口、知识检索、工具调用、AI页面；依赖dashboard公开能力 |
| pipecloud | plugins/pipecloud | 管道施工表单角色、绑定、业务隔离与施工操作，依赖 listing，范围见 docs/pipecloud-integration.md |
| notifications | plugins/notifications | 审批事件订阅、独立消息表/迁移、个人消息API、首页消息组件；依赖approval |

目录表中的 plugins 分别位于 backend/ 和 frontend/src/ 下。旧 pipecloud 模型及迁移仍由原 Django app 管理，禁止直接改变 app_label、表名、历史迁移。代码分离不自动迁移存量数据；未来若迁移模型归属须另做状态迁移和数据升级方案。

已删除助手、审批和看板的旧页面与 Python 转发模块，以及基座视图对看板和列表插件的反向导入。PipeCloud 2.0 已移除重复的私有项目与任务接口，迁移对应关系见[接入说明](pipecloud-integration.md)。新代码引用所属插件的正式实现，避免再添加兼容导入。插件不得直接修改其他插件的数据；通过其服务接口协作，核心表单写入始终调用已有业务表服务。

### 集中系统设置

CMS 账号菜单的“系统设置”进入 `/settings`，统一设置前台/后台主题、后台跟随前台和悬浮提示。普通登录用户可调整本浏览器偏好，无需管理员权限；这些偏好不改变业务权限。

插件通过前端清单 `settingsPanels` 注册分区：`id` 必须以插件 ID 加 `.` 开头，`load` 为异步组件加载器，可提供 `reset` 恢复默认函数及 `applicationPlugin` 限定可访问的应用类型。公共页面仅加载已启用且适用的分区，不直接导入插件实现。`/settings` 是保留路由。

PipeCloud 2.1.1 将语言、侧栏折叠、首页组件、业务看板和导航偏好集中到该页；旧系统设置页、路由及重复入口完全删除，不保留重定向。不再提供没有使用方的运行日志显示、消息位置和旧项目切换器说明。主题与悬浮提示沿用原本地存储键，已有有效配置继续生效。助手 2.0.1 的 Header 入口改为机器人图标按钮。前后端插件版本须配套部署，无新增数据库迁移。

### 应用菜单删除

`DELETE projects/<id>/application/` 接收 `node_id`、菜单 `revision`；删除表单时另带 `table_revision`。后端要求 `form.design`，表单额外要求 `form.delete`；仅允许所属应用删除，复用业务表的版本、关联、流程及文件保护。空分组可删除，非空分组必须先移出子节点。

插件通过后端 `menu_node_handlers` 注册本插件节点类型，描述含 `permission` 和所属插件的 `delete` 回调路径。删除和普通菜单 PATCH 都检查该权限并在项目锁及同一事务内执行清理，避免通过直接替换菜单绕过保护。看板 1.4.1 注册 `dashboard` 节点：需要 `dashboard.edit`，清除该页面的图表配置并写配置审计，不修改来源表单记录。无需新增数据库迁移。

### 登录和会话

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

开发脚本start-dev.cmd会做source-only诊断并启动后端、前端及事件工作进程三个终端；正式计划始终要求已构建前端。生产环境需用进程管理器守护`process_events --watch`。插件管理页展示心跳（90秒无更新显示过期）、队列数量和最近失败记录。排错可执行`process_events`单轮处理、`process_events --retry-dead`重新排队；也保留rebuild_notifications幂等补偿命令。每次失败/成功尝试以及手工重新排队保留记录，重新排队记录操作系统账号。失败事件不会自动删除，升级时移除仍有积压的订阅接口会被预检拦截。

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

公共助手通过 `toolbarPanels:[{id:'唯一ID',load:()=>import('./HeaderAssistant.vue')}]` 注册Header按钮与侧边面板，组件按插件启停加载，不向中央页面增加插件分支。教程通过 `helpTopics:[{id:'自身插件ID.intro',title:'标题',route:'/站内路由',steps:[{title:'步骤',text:'说明'}]}]` 提供，应用在自己的Header使用公共 `platform/help/Tutorials.vue` 按钮；步骤按普通文本显示，禁止外部地址。教程独立于AI，展示不代表执行任何业务动作。公共助手仍携带实际应用上下文并复用CMS会话。

表单查询、批量维护及业务规则设计的服务与界面约定见[平台易用性](platform-usability.md)。`batch-delete/`（POST）与 `capabilities/`（GET）位于公共 `platform/data/tables/<id>/` 下。个人常用查询功能与 `views/` 接口已移除；批量变更必须携带记录及结构版本，不能直接改写JSON字段跳过公共服务。
