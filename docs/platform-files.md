# 公共文件服务

文件内容由 `platform_core.files` 统一管理，前端入口为“个人菜单 → 后台管理 → 文件中心”。默认存放于 `backend/private_media/`，可通过 `ERP_PRIVATE_MEDIA_ROOT` 指定私有存储目录；禁止给此目录配置直接静态访问。数据库、私有目录须一并备份。服务端逐块处理上传和下载，上传超过 1 MB 后使用临时磁盘文件，单文件默认上限 50 MB，可配置 `ERP_MAX_FILE_SIZE`；扩展名白名单位于 Django 的 `ERP_FILE_EXTENSIONS`。扩展名检查不等同于病毒扫描。下载强制附件响应并禁用内容嗅探。

权限复用现有角色：应用文件使用 `project.view` / `project.edit`，表单文件使用 `form.view` / `form.record.create` / `form.record.edit`，不新增文件 ACL。共享表单的附件通过原表单的只读/读写授权访问，其他应用文件不可见；共享撤销立即阻断后续访问。只读共享不能上传、替换、解除引用、删除或恢复。一个应用文件被多张表单引用时，替换版本会影响所有引用。操作者必须具备所有相关表单的记录修改权限和写入授权。下载仍按可读引用判断。

## 接口与插件调用

所有接口带 `?project_id=<当前访问应用>`：

- `GET/POST /api/pipecloud/platform/files/`：分页列表或 multipart 上传；文件参数 `file`，可选 `table_id`。GET 可选 `table_id`、`page`、`deleted=true`。默认仅列出应用文件，选择表单时列出其文件和已关联附件。
- `GET/POST/DELETE .../files/<id>/`：版本信息、上传新版、移入回收站。上传新版使用 multipart 的 `revision` 和 `file`，删除使用 JSON 的 `revision`。
- `GET .../files/<id>/content/`：授权下载最新版本，`version=N` 下载历史版本。存储键不对客户端公开。
- `POST .../files/<id>/restore/`：使用当前 `revision` 恢复文件。
- `POST/DELETE .../files/<id>/references/`：JSON 的 `row_id`、`field` 关联/解除附件。附件必须属于记录所在应用与表单，字段必须存在；审批或业务状态锁定时禁止改变关联、替换版本。回收站记录的附件也禁止替换。

后端插件使用 `Context(user, project)`，调用 `files.upload`、`files.download`、`files.link`；调用者必须显式携带实际用户和访问应用。表单文件保留所属表单的归属；文件操作与引用、审计、事务发件箱在同一数据库事务中写入。原生 `attachment` 字段随记录保存自动同步引用，不能单独调用关联接口修改；普通插件字段的引用接口保留。约束见[公共标准字段](platform-fields.md)。

每次上传新增不可变版本，并记录 SHA256、大小、原始文件名、上传人和时间。文件本身的 `revision` 控制替换、删除与恢复并发。文件被任意记录引用时不能删除，软删除记录的引用保留到记录被永久清理。表单专属文件在清理前保护所属表单不被直接删除。

## 清理与验证

`python manage.py cleanup_files --days 30 --orphan-hours 24` 清理过期且无引用的文件回收站，并扫描私有目录内 `files/` 下的旧孤立内容。不会删除有效版本。上传失败立即清理已写入内容；进程崩溃或外层事务回滚可能留下无数据库版本的内容，由该命令在保留期后清理。定期运维任务可调用此命令，当前不会自动启动后台线程。

后端：`python manage.py test platform_core.test_files --noinput`。真实浏览器验收使用独立 MySQL 测试库和 Django live server：先启动前端，再设置 `ERP_BROWSER_URL` 为前端地址；可用 `ERP_PLAYWRIGHT_MODULE` 指定已安装的 Playwright 模块路径，`ERP_BROWSER_EXECUTABLE` 指定浏览器可执行文件。执行 `python manage.py test platform_core.test_files_browser --noinput`；未设置前端地址时该项显式跳过。测试只转发浏览器 API 到测试服务器，不模拟业务接口或文件内容。
