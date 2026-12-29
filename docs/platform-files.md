# 公共文件服务

文件内容由 `platform_core.files` 统一管理，前端入口为“个人菜单 → 后台管理 → 文件中心”。默认存放于 `backend/private_media/`，可通过 `ERP_PRIVATE_MEDIA_ROOT` 指定私有存储目录；禁止给此目录配置直接静态访问。数据库、私有目录须一并备份。服务端逐块处理上传和下载，较大上传使用临时磁盘文件。文件中心上传及上传新版不设文件大小限制，扩展名、权限、版本与空文件校验继续执行；其他上传默认单文件上限为 1 GiB，可配置 `ERP_MAX_FILE_SIZE`。PCF/IDF 上传无数量和批次总容量限制。扩展名白名单位于 Django 的 `ERP_FILE_EXTENSIONS`，扩展名检查不等同于病毒扫描。下载强制附件响应并禁用内容嗅探。

文件列表的操作权限按引用表单和数据库中的锁定状态计算，不加载全部引用记录的字段内容。上传先在应用锁外写入唯一内容文件，再在短事务内重新校验权限、版本和目录并登记元数据；登记失败会删除该临时内容，不延长同应用其他写操作对磁盘复制的等待。

权限复用现有角色：应用文件使用 `project.view` / `project.edit`，表单文件使用 `form.view` / `form.record.create` / `form.record.edit`，不新增文件 ACL。共享表单的附件通过原表单的只读/读写授权访问，其他应用文件不可见；共享撤销立即阻断后续访问。只读共享不能上传、替换、解除引用、删除或恢复。一个应用文件被多张表单引用时，替换版本会影响所有引用。操作者必须具备所有相关表单的记录修改权限和写入授权。下载仍按可读引用判断。

## 文件夹与视图

文件中心采用文件管理器布局：左侧目录树与应用/表单范围，顶部操作栏和路径地址栏，右侧紧凑文件列表或图标视图，底部显示数量与分页。目录树逐层展开加载，每次最多读取 50 个子目录，余下通过“加载更多文件夹”获取。单击选中，双击或 Enter 打开文件夹；双击文件查看版本。下载、版本、上传新版、移动和删除集中在顶部选中项操作栏、右键菜单及条目“更多”菜单，图标区不堆叠操作按钮。省略号和右键菜单只操作对应条目，不改变当前选中项或多选范围；顶部工具栏保持固定高度，切换文件和文件夹时不跳动。支持 Ctrl/Cmd 切换多选、Shift 选择连续文件；在列表或图标区的空白处按住鼠标左键拖动可框选当前页文件和文件夹；列表行内的空白（包括文件名单元格剩余区域）也可作为起点，不必在列表下方预留空白，移动超过 5 像素后开始框选，普通点击仍选择该行，名称、图标、复选框和省略号保留原操作，Ctrl/Cmd 框选切换选中、Shift 框选追加，Esc 取消本次框选并恢复原选择。拖到文件区边缘会自动滚动，只处理当前页已渲染条目。文件和文件夹在列表首列、图标左上角都有选择框；本页全选包含两者。框选或勾选产生的混合选择通过“移动所选项目”统一移动，对已选条目打开右键菜单执行移动也会处理整个选择集，不再忽略文件或文件夹。后端先校验全组权限、位置/结构版本、目标循环和目录名称冲突，再在同一事务中移动；任一失败则整组不变。选中祖先及其内部条目时只移动祖先，保持原目录层级；手机端通过“目录导航”展开目录栏。支持新建、重命名、子文件夹、面包屑和上一级导航。列表与图标视图使用相同的分页数据，文件与子文件夹合计每页最多 50 项；进入目录只查询当前层，不下载全部文件、整棵目录树或图片缩略图。可以搜索当前目录、按扩展名筛选并调整文件排序；回收站集中显示当前范围的已删除文件。

文件支持单个或勾选当前页后批量移动，文件夹也可移动到同一范围的其他目录，后端阻止循环、越权、重复名称与并发覆盖。文件夹继承应用或表单权限，不新增独立 ACL；创建、改名和移动使用应用编辑或表单记录编辑权限，删除空文件夹还要求 `files.delete`。共享表单保持原只读/读写限制。应用附件在表单中可见时，其目录归属仍由应用管理，不能借表单范围移动。

归档位置只保存在数据库，不改动物理存储路径、文件 ID、内容版本、下载链接或记录引用。位置并发使用 `location_revision`，与内容 `revision` 分开，因此移动文件不会使排队中的解析任务仅因目录变化而失效。删除文件夹仅允许空目录；有子文件夹、文件（含回收站）或有效未完成上传时拒绝删除。恢复文件回到原文件夹。旧文件默认位于根目录，不自动整理。新迁移 `erp_platform.0033_file_folders` 增加目录模型、位置字段与索引，执行 `python manage.py migrate` 后使用。

文件格式图标由基础平台 `frontend/src/platform/icons/catalog.js` 统一定义，覆盖 PDF、办公文档、图片、压缩包、代码、PCF/IDF/CAD、模型等类型，未知类型显示通用图标。`PlatformIcon.vue` 是统一渲染入口，`FileIcon.vue` 根据文件扩展名选择语义图标；文件中心、上传已选列表、云端文件选择器和现有菜单均复用此入口。增加格式修改 `fileIconGroups`，更换图形或颜色修改 `platformIcons`；菜单图形集中在 `icons/menuIcons.js`，原 `coloredMenuIcons.js` 保留兼容导出。图标直接使用现有本地图标资源，无额外图标网络请求或新增依赖。

## 接口与插件调用

所有接口带 `?project_id=<当前访问应用>`：

- `GET/POST /api/pipecloud/platform/files/`：分页列表或 multipart 上传；文件参数 `file`，可选 `table_id`。GET 可选 `table_id`、`page`、`deleted=true`、`search`、`extension`、`order=recent|oldest|name`。指定 `folder_id=root` 或目录 ID 时返回当前层的 `folders`、`files`、`breadcrumbs`，合计分页；不传 `folder_id` 保持原跨目录文件列表，兼容附件和解析来源选择。上传可带 `folder_id`。默认仅列出应用文件，选择表单时列出其文件和已关联附件。
- `GET/POST .../files/folders/`：分页读取子目录或创建目录，参数 `table_id`、`parent_id`、`page`；创建提交 `name`。
- `PATCH/DELETE .../files/folders/<id>/`：使用 `revision`、`table_id` 重命名、移动或删除空目录；PATCH 可提交 `name`、`parent_id`。
- `POST .../files/move/`：提交 `table_id`、目标 `folder_id`、`files: [{id, location_revision}]` 及 `folders: [{id, revision}]`，整批校验后在同一事务中移动。可只传文件或只传文件夹，任一冲突整批回滚；祖先目录已包含的后代不重复移动。
- `GET/POST/DELETE .../files/<id>/`：版本信息、上传新版、移入回收站。上传新版使用 multipart 的 `revision` 和 `file`，删除使用 JSON 的 `revision`。
- `GET .../files/<id>/content/`：授权下载最新版本，`version=N` 下载历史版本。存储键不对客户端公开。
- `POST .../files/<id>/restore/`：使用当前 `revision` 恢复文件。
- `POST/DELETE .../files/<id>/references/`：JSON 的 `row_id`、`field` 关联/解除附件。附件必须属于记录所在应用与表单，字段必须存在；审批或业务状态锁定时禁止改变关联、替换版本。回收站记录的附件也禁止替换。

后端插件使用 `Context(user, project)`，调用 `files.upload`、`files.download`、`files.link`；调用者必须显式携带实际用户和访问应用。表单文件保留所属表单的归属；文件操作与引用、审计、事务发件箱在同一数据库事务中写入。原生 `attachment` 字段随记录保存自动同步引用，不能单独调用关联接口修改；普通插件字段的引用接口保留。约束见[公共标准字段](forms.md#fields)。

每次上传新增不可变版本，并记录 SHA256、大小、原始文件名、上传人和时间。文件本身的 `revision` 控制替换、删除与恢复并发。文件被任意记录引用时不能删除，软删除记录的引用保留到记录被永久清理。表单专属文件在清理前保护所属表单不被直接删除。

## 清理与验证

回收站默认保留 30 天，从删除时间开始计时。系统管理员可在文件中心的“回收站设置”调整为 1 至 3650 天，设置保存在数据库并对所有应用生效。缩短保留时间可能使已有回收站文件立即到期，清理后无法恢复。

现有 `process_events --watch` 后台进程每小时检查一次，自动清理到期且无引用、无保护依赖的文件及其所有版本，保留永久清理审计。数据库锁防止多进程重复执行，并串行化清理与保留天数修改。发生错误时保留重试机会，不中断事件投递。部署必须运行事件工作进程，未运行时不会自动清理。

`GET /api/pipecloud/platform/files/retention/` 查询设置，`PATCH` 使用 `days` 和 `revision` 修改，仅系统管理员可写，不需要应用参数。保留天数仅系统管理员可修改。删除文件还要求 `files.delete` 权限；预设管理员初始没有此权限，之后可在角色配置中调整。

可手动运行 `python manage.py cleanup_files --orphan-hours 24`，默认读取数据库保留天数；`--days N` 显式覆盖本次命令。清理还会扫描 `files/` 下超过 24 小时且无数据库版本的孤立内容，不删除有效版本。

## 分片上传与恢复

文件中心超过 8 MiB 的文件使用 8 MiB 分片，支持暂停、重试和续传，不限制总文件大小；设计文件上传仍限制单文件 1 GiB。同一文件重新选择后可在会话有效期内继续上传。

所有请求沿用登录、CSRF、应用范围及文件权限校验：

| 操作 | 接口与参数 |
| --- | --- |
| 创建或恢复上传 | `POST /api/pipecloud/platform/files/uploads/`，提交 `name`、`size`、`fingerprint` 及可选 `table_id`、`folder_id`、`target_id`、`revision` |
| 查询已接收进度 | `GET /api/pipecloud/platform/files/uploads/<uuid>/` |
| 提交分片 | `PATCH /api/pipecloud/platform/files/uploads/<uuid>/`，使用 `Upload-Offset` 和二进制请求体 |
| 确认完成 | `POST /api/pipecloud/platform/files/uploads/<uuid>/complete/`，生成正式文件版本；重复确认返回同一结果 |

分片按上传会话串行写入，严格校验位置和长度；重传内容必须与已接收内容一致。恢复时先查询进度，完成响应丢失时查询既有结果，避免重复创建文件。每次操作重新校验权限及目标文件版本，不能用旧上传会话绕过撤权或版本冲突。

续传会话空闲 24 小时后过期，临时分片保存在私有目录 `_upload_sessions/`，文件维护进程和 `cleanup_files` 清理过期会话及其临时内容。部署需要执行 `erp_platform.0031_resumable_file_uploads` 迁移。阶段测量与恢复验收记录见 [基础平台优化记录](development/records/platform-optimization-phase2.md)。

## 验证入口

后端：`python manage.py test platform_core.test_files --noinput`。真实浏览器验收使用独立 MySQL 测试库和 Django live server：先启动前端，再设置 `ERP_BROWSER_URL` 为前端地址；可用 `ERP_PLAYWRIGHT_MODULE` 指定已安装的 Playwright 模块路径，`ERP_BROWSER_EXECUTABLE` 指定浏览器可执行文件。执行 `python manage.py test platform_core.test_files_browser --noinput`；未设置前端地址时该项显式跳过。测试只转发浏览器 API 到测试服务器，不模拟业务接口或文件内容。


## 设计文件来源选择

公共 `platform_core.file_sources.listing` 为 PCF/IDF 与预制深度提供只读目录浏览和分页枚举，两个插件沿用各自的 `/sources/files/` 接口并校验计算应用权限，随后以来源应用用户上下文调用公共服务。

请求 `source_project_id`、`folder_id=root|ID`，可选 `table_id`、`search`、`page`，返回同层 `folders`、`files`、`breadcrumbs`、可读 `scopes` 与合计 `total`。当前应用只能查看自身归属文件；选择表单时须有该来源表单的读取权限。未传 `folder_id` 继续返回旧的跨目录可读文件列表。

整目录选择由公共 `platform_core.file_selection` 接收规则。勾选目录时不递归请求文件，默认包含全部子目录；开始任务时后端才展开目录并固定 `{id, revision, unit}` 清单。其他格式、回收站及空目录自动跳过；全空返回 `{job:null, skipped:true}`，不创建任务。权限或版本错误仍拒绝请求。

两个插件的 `/runs/` 支持原有显式 `files` 清单，以及新增 JSON `selection`：`folders` 和 `excluded_folders` 为 `{folder_id, table_id, revision}`，选中目录还可指定 `unit`；`folder_id:null` 表示指定表单范围的根目录，根目录不要求 revision。`excluded_files` 是取消的文件 ID，`units` 为单文件 `{id, revision, unit}` 覆盖。目录规则以更具体的目录优先，最终与显式文件取并集并去重。后端校验实际目录范围、读取权限和版本，不信任前端路径。

“仅看已选”通过 `POST /sources/selection/` 发送 `source_project_id`、`files`、`selection`、`search`、`page`，每页最多 50 条元数据，附 `folder_path` 供界面显示选择状态。此预览不读取文件内容，也不固定最终任务清单。旧 `cursor=start` 枚举接口保留兼容，当前选择组件不再调用。



### 可复用管理器

公共上传组件支持目录选取；文件去重同时比较相对路径、名称、大小和修改时间，保留不同目录中的同名文件。

`frontend/src/platform/files/FileManager.vue` 统一实现工具栏、目录树、路径、列表/图标视图、复选框、分页、菜单和选中状态。文件中心仅负责接口、权限与编辑弹窗，PCF/IDF 和预制深度通过同一组件的 `contentSelection`、`embedded`、`features`、`columns`、`folderLoader` 和插槽配置接入来源选择。

`features` 可分别启停上传、新建目录、重命名、移动、删除、下载、版本、回收站、排序及框选。文件中心启用管理与框选；设计来源选择关闭写操作及框选，目录复选框表示选择目录中的设计文件，支持整个目录选择和单个文件勾选。范围控件、批量单元设置和单文件单元编辑分别放在组件插槽中。“仅看已选”在同一管理器内切换数据视图，不再另建下方已选列表；选择摘要始终显示在工具栏和状态栏，规则模式分别显示目录与单独文件数，目录或分页切换保留文件选择。
