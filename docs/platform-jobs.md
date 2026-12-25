# 公共任务中心

当前使用 MySQL 持久队列，不引入 Redis。插件调用 `platform_core.jobs.enqueue(Context(user, project), kind, payload)`；查询、取消、重试走统一接口，避免与队列实现耦合。后续引入 Redis 时，可保留任务元数据、接口与插件处理函数，替换派发实现；当前不预造第二套队列。

后台管理的“任务中心”显示当前用户在所选应用提交的任务。任务有排队、执行中、成功、失败、取消状态及执行尝试历史。只有活动任务才每 5 秒刷新；失败详情和结果下载按当前权限校验。公共表单列表提供“导出 CSV”，结果通过文件中心的授权下载接口获取。导出使用 MySQL 单事务只读快照，跨页期间其他人修改记录不会混入导出；表格文本中的公式前缀会转义。结果文件与成功状态在同一数据库事务中提交。导出读取不会锁定业务记录，文件大小沿用文件中心限制。

前端统一使用 `frontend/src/platform/jobs/api.js` 的 `submitJob(projectId, kind, payload, key)`、`waitForJob(projectId, job, options)` 与 `cancelJob(id, projectId)`。轮询和取消要传提交时的应用 ID。中止浏览器的轮询只停止等待，要终止服务端任务须显式取消。

## 运行和部署

任务结果同时保存文件 ID 与版本号，下载固定版本；后续上传新版文件不会悄悄改变原任务的导出结果。

升级执行 `python manage.py migrate`。新增 `erp_platform.0011` 只创建任务、尝试历史与定时配置表，不修改业务数据。

- `python manage.py job_worker` 处理一项就退出，也会检查到期定时任务、过期租约。
- `python manage.py job_worker --watch --interval 2` 持续处理。可以启动多个进程；使用 MySQL `SKIP LOCKED` 避免重复领取。
- `start-dev.cmd` 会同时启动任务与事件工作终端。生产中由进程管理器分别维护 Django、任务 worker 和现有事件 worker，重启时先迁移数据库。

任务 worker 启动独立子进程执行处理函数，并定期续租。取消或超时会终止子进程，未提交事务由数据库回滚。父进程崩溃后，其他 worker 会在租约过期后恢复任务。旧子进程使用失效令牌无法提交受保护的业务写入或结果。任务默认最多执行 3 次，失败采用退避；校验或权限错误直接失败，禁止未授权执行。权限在提交和执行时重新检查。

定时配置复用 `project.edit` 和实际任务权限。界面提供按小时/天/周导出，可暂停、恢复、删除；不要求编辑 JSON。已有任务未结束时跳过本次，停机期间不补发积压周期。成员失效或权限撤销会自动暂停定时任务并保留原因。删除定时配置不会删除历史任务。任务列表和取消操作要求用户在所选应用仍有有效权限，任务详情和重试还要通过对应处理器的授权检查。

插件停用期间，该插件的处理器及其所属应用中的通用任务均暂缓，恢复启用后继续领取。事件工作进程只从当前已注册的事件与订阅者组合中领取投递；停用订阅者的历史积压保留，不占据有效订阅者的领取批次。表单删除或共享撤销时，受影响的定时任务自动暂停，保留原因并递增配置版本。同一轮中其他有效的定时任务继续派发。

## 插件契约

清单可声明：

```python
job_handlers={
    'example.calculate': {
        'title': '业务计算',
        'handler': 'plugins.example.jobs.calculate',
        'authorize': 'plugins.example.jobs.authorize',
        'timeout': 600,
        'attempts': 3,
    },
}
```

任务名和两个回调都必须属于声明插件；预检验证回调可调用。`authorize(context, payload)` 校验参数、实际应用角色和所有表单范围，包括共享模式；不能只检查权限代码而忽略目标数据归属。`handler(job_context, payload)` 返回小型 JSON 对象，或在最终事务中调用 `job_context.complete(result)`。参数、结果各最多 64 KB，大内容通过公共文件服务传递。超时上限 3600 秒，尝试次数上限 5。

长任务定期调用 `job_context.checkpoint(0..99, message)`。业务写入必须在短的 `with job_context.atomic():` 内完成，里面复用公共数据服务；提交时再检查租约与截止时间。单个原子步骤须短于租约时间，超时回滚。需要将结果文件和业务写入与任务成功一起提交时，在这个事务内调用 `complete`。外部系统副作用和已单独提交的分步操作须由插件自行保证幂等，任务采用至少一次执行语义；不能承诺任意处理函数天然只执行一次。插件代码是受信代码，租约不是进程安全沙箱。

`enqueue` 的 `key` 在应用、用户和任务类型内唯一，重复提交相同参数返回原任务；同键不同参数拒绝。手动重试生成新任务，使用 `retry_of` 保留来源。SDK `schedule` 支持 60 秒至 365 天间隔，修改使用版本号，界面只提供常用间隔。

## HTTP 与验证

接口位于 `/api/pipecloud/platform/jobs/`，均带 `project_id`：

- `GET/POST`：我的任务分页列表/提交任务（`kind`、`payload`、可选 `key`、`title`）。
- `<id>/`：状态、结果与尝试历史；`<id>/cancel/`、`<id>/retry/` 接受 POST。
- `schedules/`：GET/POST 我的定时任务；`schedules/<id>/` 的 PATCH 切换启用，DELETE 删除，两者均需 `revision`。

后端检查：`python manage.py test platform_core.test_jobs --noinput`，使用独立 MySQL 和私有临时目录，验证实际子进程导出、超时杀进程、运行中取消、并发领取、过期恢复、权限撤销、只读共享及快照一致性。真实界面验收沿用文件中心测试的 `ERP_BROWSER_URL`、`ERP_PLAYWRIGHT_MODULE`、`ERP_BROWSER_EXECUTABLE`，执行 `python manage.py test platform_core.test_jobs_browser --noinput`；连接真实 Django live server 和子进程 worker，不模拟任务或下载接口。
