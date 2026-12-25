# 后端数据接口与对外开放方案

核对日期：2026-12-24。本文依据当前工作区代码整理，包含尚未提交的代码；不代表线上部署版本。完整路由声明见[接口路由清单](backend-api-routes.md)。

## 1. 当前能否对外开放

现有后端已具备 HTTP JSON 接口、应用范围校验、角色与表单权限、数据类型与关联校验、记录版本控制，可复用为对外数据服务的基础。

**已实现后台发放 API 密钥和独立只读开放接口。** 开放地址为 `/api/pipecloud/open-api/v1/`，使用 `Authorization: Bearer <密钥>`；支持永久、临时两类密钥。助手插件中的 AI API Key 是调用外部模型的出站凭据，与此无关。

首批开放指定表单的结构和记录查询；写入保持内部使用。对外调用必须同时满足有效密钥、接口白名单、应用及表单授权、绑定调用身份的现有角色权限。不能仅凭持有一个密钥获得全部接口权限。

本文第 2—5 节描述内部会话接口，第 6—9 节描述已实现的密钥管理、外部接口及部署。第三方应对接独立开放入口，内部路径不接受密钥登录。公网连通性还取决于实际部署域名、HTTPS、代理、防火墙及插件启用状态。

## 2. 现有调用约定

业务接口基础路径：`/api/pipecloud/`，以下表格均省略此前缀。路径末尾保留 `/`。

| 项目 | 现有约定 |
| --- | --- |
| 认证 | Django Session Cookie；未登录或账户停用，业务接口中间件返回 401 |
| CSRF | 由 Django CSRF 中间件校验写请求；发送 `X-CSRFToken` 并保留 Cookie |
| 应用范围 | 无应用路径参数时使用 `?project_id=<应用ID>`；请求体中的 `project_id` 不代替访问范围 |
| 范围一致性 | 不允许重复 `project_id`；路径中的应用 ID 必须与查询参数一致 |
| 请求体 | JSON 对象，`Content-Type: application/json`；上传接口按各自 multipart/分片协议 |
| 资源标识 | 表单、记录、文件等 ID 由当前实例查询取得，不把本机 ID 写入共享初始化配置 |
| 权限 | 后端同时检查行为权限与应用、表单范围；跨应用表单仍需显式共享授权 |
| 数据可见性 | 当前以表单为授权边界；授权读表意味着可以读取该表全部字段和记录，不提供额外字段级、行级策略 |

现有会话调用顺序：

1. `GET accounts/csrf/`，取得 JSON 中的 `token`，同时保存 Cookie。
2. `POST accounts/session/`，发送 `{"username":"调用账户","password":"账户密码"}`，携带 Cookie 和 `X-CSRFToken`。
3. 登录会轮换 CSRF token，登录后重新调用 `GET accounts/csrf/`，后续写操作使用新 token。
4. 在同一 Cookie 会话中调用授权范围内的数据接口；需要应用范围时附加 `project_id`。
5. `DELETE accounts/session/` 退出登录，同样携带 CSRF token。

上述流程可用于现有系统联调。第三方正式集成应使用第 6 节设计的独立密钥入口，避免把管理员密码交给外部系统。

## 3. 核心数据接口

### 3.1 表单与记录

| 方法 | 相对路径 | 说明及主要权限 | 开放建议 |
| --- | --- | --- | --- |
| GET | `business-tables/` | 可访问表单目录；`form.view` | 首批候选，需过滤为密钥明确授权的表单 |
| GET | `business-tables/{table_id}/` | 表单结构，返回 `table`；`form.view` | 首批候选 |
| GET | `business-tables/{table_id}/rows/` | 分页读取；`form.view` | 首批候选 |
| GET / POST | `platform/data/tables/{table_id}/query/` | 结构化查询、聚合；`form.view`；POST 在此为读取 | 首批仅开放普通查询，聚合按需求纳入白名单 |
| POST | `business-tables/{table_id}/rows/` | 新增，返回 `row`；`form.record.create` | 后续按需 |
| PATCH | `business-tables/{table_id}/rows/{row_id}/` | 修改，返回 `row`；`form.record.edit` | 后续按需 |
| DELETE | `business-tables/{table_id}/rows/{row_id}/` | 删除；`form.record.delete`，携带记录版本 | 暂不开放 |
| POST | `platform/data/tables/{table_id}/batch/` | 批量新增/修改；逐项校验 create/edit 权限 | 后续按需，需重试幂等机制 |
| GET | `business-tables/target-options/` | 关联唯一键候选，参数 `table`、`field`、`q` | 暂不开放，避免旁路读取未授权表 |
| GET | `business-tables/{table_id}/rows/{row_id}/links/` | 关联记录 | 暂不开放，需检查每个关联目标的密钥授权 |
| GET | `platform/data/tables/{table_id}/capabilities/` | 可用计算字段和状态动作 | 内部使用 |
| POST | `platform/data/tables/{table_id}/rows/{row_id}/actions/{action_id}/` | 执行业务状态动作 | 暂不开放，需单独定义业务契约 |

其余结构设计、批量删除、回收站、恢复、彻底删除、历史、主从表和结构升级路由见清单，首批保持内部使用。

### 3.2 分页与查询参数

`GET business-tables/{table_id}/rows/?project_id=...` 接受：

| 参数 | 格式 | 说明 |
| --- | --- | --- |
| `page` | 整数 | 默认 1，至少 1；超出末页时返回末页 |
| `page_size` | 整数 | 默认 50，范围 1—500 |
| `filter` | JSON 对象字符串 | 筛选表达式，需 URL 编码 |
| `sort` | JSON 数组字符串 | 最多 5 个字段；例 `[{"field":"code","direction":"asc"}]` |
| `fields` | JSON 字符串数组 | 返回字段 key，不是字段显示名称 |
| `expand` | JSON 对象数组字符串 | 最多 5 个关联展开；对外首批禁用，后续必须检查关联表授权 |

`platform/data/tables/{table_id}/query/` 的 POST 请求直接传查询对象；GET 通过 `spec` 参数传入完整 JSON 对象字符串。两者均需 `?project_id=...`。

以下 `code`、`quantity` 仅为说明字段，实际调用应先读取表结构，使用实际字段 key：

```json
{
  "page": 1,
  "page_size": 50,
  "fields": ["code", "quantity"],
  "filter": {
    "all": [
      {"field": "code", "op": "startswith", "value": "P-"},
      {"field": "quantity", "op": "gte", "value": 1}
    ]
  },
  "sort": [{"field": "code", "direction": "asc"}]
}
```

普通查询响应的关键结构如下；`table` 有更多结构与权限元数据，此处为节选：

```json
{
  "table": {"id": 123, "name": "材料表", "revision": 3},
  "rows": [{"id": 456, "values": {"code": "P-001", "quantity": 10}, "revision": 2, "state": "draft"}],
  "total": 1,
  "page": 1,
  "page_size": 50,
  "totalPages": 1
}
```

筛选支持 `eq / ne / gt / gte / lt / lte / in / contains / startswith / isnull`，组合使用 `all / any / not`。`in` 最多 100 项，单个组合最多 50 项；表达式深度最多 6，总节点最多 100。文本匹配仅适用于文本字段，结构字段仅支持空值筛选。

结构化 query 还支持 `group_by`（最多 3 个字段）、`metrics`（最多 20 个指标；`count/sum/avg/min/max`）；分组结果最多 1000 组。聚合响应使用 `groups/group_by/metrics`，不使用普通记录分页结构。`sum/avg` 仅适用于数字字段。

query 的连续浏览使用 `"cursor":"start"` 启动，后续原样传回 `next_cursor`，保持查询其他条件一致。此模式只支持默认记录顺序，不能设置非空 `sort`；返回 `has_more/next_cursor`，`total/totalPages` 为 null。游标有效期 1 小时，绑定用户、应用、表单、结构版本和查询条件。连续浏览不提供跨请求的一致性快照，也不等同于可靠的增量同步协议。

### 3.3 写入与版本

当前新增请求示例：

```json
{"schemaRevision": 3, "values": {"code": "P-002", "quantity": 5}}
```

修改请求在上述基础上附加 `"revision":2`，发送至记录路径。`schemaRevision` 来自表结构的 `revision`，记录 `revision` 来自记录响应；修改会合并已有字段，仍由后端验证字段类型、必填、唯一性、关联与业务状态。

批量接口示例：

```json
{
  "schemaRevision": 3,
  "records": [
    {"values": {"code": "P-003", "quantity": 8}},
    {"id": 456, "revision": 2, "values": {"quantity": 12}}
  ]
}
```

每批 1—500 条，成功返回 `{"rows":[...]}`；事务中执行，一条失败则整批回滚。当前这些接口没有可供第三方依赖的通用幂等键契约，新增/批量写入超时后不能直接盲目重试。

## 4. 其他接口的开放边界

| 模块 | 当前路由范围（省略统一前缀） | 建议 |
| --- | --- | --- |
| 应用 | `projects/`、`projects/{id}/`、应用布局和能力 | 如开放读取，只返回密钥明确授权的应用；新建、删除和排序保留内部 |
| 文件中心 | `platform/files/`、上传会话、详情、`content/`、引用及恢复 | 第二阶段按需开放；必须核实文件归属、引用权限及密钥资源范围，不能开放私有存储目录 |
| 任务中心 | `platform/jobs/`、任务详情、导入、重试、取消及调度 | 仅在开放异步业务后配套开放对应任务查询，不能返回全部任务 |
| 组织与字典 | `platform/directory/`、部门、人员、字典 | 字典读取可后续评估；组织人员及管理操作保留内部 |
| 表单模板 | `platform/form-templates/` | 保留内部，尤其是创建表单操作 |
| 审批 | `workflows/definitions/`、`instances/`、实例详情 | 暂不开放，先明确提交、审批人身份和状态流转契约 |
| 看板 | `projects/{id}/data-dashboard/` 及 `board/` 等 | 可后续独立定义只读输出，审查钻取与源表授权 |
| PipeCloud | `pipecloud/` 及其模型、业务适配、发布与升级入口 | 首批通过授权 CMS 表单读取；业务动作另行评估 |
| PCF/IDF、预制深化 | `pcf_idf/`、`prefab_depth/` | 暂不开放解析、上传和执行任务，需额外资源限制及任务契约 |
| 账户、角色、共享、插件配置与管理、AI、通知、教程 | 见路由清单 | 保留内部；插件配置不能作为明文密钥仓库 |

`/health/` 为现有 GET/HEAD 健康检查，只返回 `status`，数据库不可用时返回 503；不属于对外业务数据 API。插件路由是否存在取决于实际启用状态，不能以本清单代替部署检查。

## 5. 现有错误处理

常见错误为 `{"error":"错误信息"}`，但当前没有覆盖全部模块的统一错误码或响应封装。不要假定所有错误都是 JSON：CSRF、部分方法限制和部署代理可能返回其他格式。

| HTTP 状态 | 当前含义 |
| --- | --- |
| 400 | JSON/字段/范围/分页错误、业务规则不满足；部分版本或唯一键冲突也返回 400 |
| 401 | API 中间件拒绝未登录或停用用户，或登录凭据错误 |
| 403 | 权限不足、资源范围不允许或 CSRF 校验失败 |
| 404 | 资源不存在或不可访问；某些不存在的应用范围返回 400 |
| 405 | 请求方法不支持 |
| 409 | 部分数据端点捕获到唯一键或并发冲突；当前不是所有版本冲突都统一返回 409 |
| 429 | 目前登录/注册存在局部限流，不代表业务 API 已有通用限流 |
| 503 | 健康检查失败或部分应用初始化未完成 |

## 6. 密钥类型与后台管理

用户确定密钥分为**永久密钥**和**临时密钥**。

| 规则 | 永久密钥 | 临时密钥 |
| --- | --- | --- |
| 有效期 | 不自动到期，`expires_at` 必须为空 | 必须设置未来的 `expires_at`，到期由后端立即拒绝 |
| 使用次数 | 有效期间可重复调用 | 到期前可重复调用；临时不等于一次性 |
| 停用/撤销 | 支持，立即拒绝后续请求 | 支持，无需等待到期 |
| 典型用途 | 已授权的长期系统集成 | 短期联调、临时数据交付 |
| 身份和范围 | 均绑定专用非管理员调用账户、应用、表单及允许操作 | 同左，不因临时使用而扩大权限 |

时间使用带时区时间戳传输、UTC 存储，后台按本地时区显示。判定规则为 `当前时间 >= expires_at` 即失效，不能依赖定时任务清理后才失效。请求在认证时检查状态；撤销阻止后续请求，不承诺取消已经进入执行的请求。

系统管理员进入后台“开放接口”，页面地址 `/management/open-api`。管理权限由后端检查。创建内容：名称、用途、调用账户、密钥类型、到期时间（临时必填、永久不显示）、允许应用、允许表单、接口操作、调用频率。必须明确选择至少一个应用/表单组合，不使用空列表表示“全部”。禁止绑定超级管理员；候选表单只来自绑定账户当前可读取范围。

创建成功后仅展示一次完整密钥供复制，可点击“验证调用”测试独立密钥认证；列表展示名称、调用账户、类型、掩码、状态、授权摘要、到期时间、最后调用时间。丢失后通过轮换获得新密钥，不提供找回原文。轮换原子地签发新密钥、撤销旧密钥；新密钥继承原授权与到期时间。停用可以恢复，撤销不可恢复；过期密钥不通过修改日期复活，重新签发新密钥。类型、授权及有效期创建后不原地修改，需要变化时重新签发。

密钥使用标准安全随机生成方式；服务端仅存不可还原的摘要与可检索标识，复用成熟的校验与恒定时间比较方式。不得写入插件偏好 JSON、业务表单、前端环境变量或日志；不能复用 Django `SECRET_KEY`、用户密码或 AI 服务密钥。

管理接口仍使用登录会话与写请求 CSRF，且仅系统管理员可访问。以下路径省略 `/api/pipecloud/`：

| 方法 | 管理路径 | 说明 |
| --- | --- | --- |
| GET / POST | `open-api/keys/` | 列表 / 创建；创建对象包含 `name/purpose/actor_id/kind/expires_at/scopes/rate_limit/grants`，grants 每项为 `project_id/table_id` |
| PATCH | `open-api/keys/{key_id}/` | 请求 `{"revision":1,"status":"disabled"}`；status 支持 active/disabled/revoked，版本冲突返回 409 |
| POST | `open-api/keys/{key_id}/rotate/` | 请求 `{"revision":1}`；签发新密钥并撤销旧密钥 |
| GET | `open-api/options/` | 返回有效非管理员账户及能力；附 `?actor_id=...` 返回该账户可读取的应用/表单 |
| GET | `open-api/audit/` | 最近 200 条审计，可附 `?key_id=...` 过滤 |
| GET | `open-api/schema/` | 管理员下载 OpenAPI 文档，不需要持有调用密钥 |

创建和轮换返回 `{"key":{...},"secret":"完整密钥"}`，其余列表/状态响应不含 secret 或摘要。`key_id` 为 UUID。管理接口不属于可授予密钥的开放能力。

## 7. 对外入口及鉴权

独立版本入口为 `/api/pipecloud/open-api/v1/`，只注册以下方法与路径：

| 方法 | 相对开放入口的路径 | 授权能力 |
| --- | --- | --- |
| GET | `/applications/` | `applications.read`，只返回已授权且当前账户可访问的应用 |
| GET | `/applications/{project_id}/tables/` | `tables.read`，仅已授权表单 |
| GET | `/applications/{project_id}/tables/{table_id}/` | `tables.read`，读取结构 |
| POST | `/applications/{project_id}/tables/{table_id}/query/` | `records.read`，语义为读取；拒绝关联展开及聚合 |
| GET | `/openapi.json` | 任意有效密钥，返回 OpenAPI 3.1 文档 |

能力名称是外部密钥的操作白名单，仍要同时检查现有 `project.view/form.view` 等权限及表单资源范围。复用公共数据服务，不能把外部 URL 直接代理到任意内部接口。

外部系统在自己的服务端保存后台取得的密钥，调用时使用：

```http
POST /api/pipecloud/open-api/v1/applications/123/tables/456/query/
Authorization: Bearer <后台生成的永久或临时密钥>
Content-Type: application/json

{"page":1,"page_size":50}
```

上述 ID 为示意，需要从授权应用、表单目录取得实际值。所有开放接口拒绝 URL 查询参数，查询条件放在 POST JSON 中，密钥放在 Authorization 头。请求体最多 64KB。服务端集成使用 HTTPS；浏览器不保存长期集成密钥。当前不开放跨域；第三方服务端调用不受浏览器 CORS 限制。

成功响应与内部接口分开固定：应用目录为 `{"applications":[{"id":123,"name":"应用"}]}`；表单目录为 `{"tables":[...]}`；单表结构为 `{"table":...}`。结构对象仅返回 `id/name/revision/fields`。查询响应保留第 3.2 节的 `rows/total/page/page_size/totalPages` 以及游标信息，记录只返回 `id/values/revision/state`。不返回内部权限清单、附件/人员显示元数据。`fields` 是业务结构元数据，授权仍以整张表为单位。

开放 query 请求仅接受 `filter/sort/fields/page/page_size/cursor`，分页和筛选语法见第 3.2 节；`expand/group_by/metrics` 即使为空也拒绝。完整可导入契约从后台“接口文档”下载，或携带密钥读取 `/openapi.json`。

每次请求检查密钥格式与摘要、启用/撤销状态及有效期、绑定账户有效性与非管理员身份，并通过 MySQL 行锁计入每分钟限额；随后检查接口操作、应用/表单授权、当前角色及共享规则、插件与应用状态。任何一项失败都拒绝。已认证但方法或参数错误的调用同样计入限额。密钥不能自行扩大底层账户权限，角色或共享授权撤回后即时反映到后续请求。

跨应用共享表单须同时满足现有共享授权和密钥显式授权；首批禁用关联展开、关联候选、关联链接与文件读取，以防止读取未授权目标。未来开放这些能力时逐个校验目标资源，不能只检查源表。

密钥只用于独立开放入口，对现有内部路径提交密钥不产生登录权限。开放入口仅接受请求头密钥，不能在密钥缺失/无效时回退到 Cookie 会话；这也是局部处理 CSRF 的前提。保留现有后台与业务页面的会话、CSRF 和权限链路，不全局关闭 CSRF。

开放入口统一返回 `{"code":"错误码","message":"错误信息","request_id":"请求UUID"}`：无效、停用、过期、撤销密钥或账户不可用统一 401（`invalid_key`）；接口权限不足 403（`scope_denied`）；不可访问资源 404（`not_found`）；参数错误 400（`invalid_request`）；方法不支持 405（`method_not_allowed`）；限流 429（`rate_limited`，提供 `Retry-After`）；数据库或审计不可用 503（`service_unavailable`）。401 响应附 `WWW-Authenticate: Bearer`，405 提供 `Allow`。处理过的开放请求均返回 `X-Request-ID`，便于对照审计。当前未注册的 URL、网关或服务器层错误仍可能使用部署层错误格式。

## 8. 实现、迁移与部署

实现位于前后端 `plugins/open_api/`。插件沿用 `/api/pipecloud/` URL 挂载，因此 Vite 与 Docker Nginx 现有 `/api/` 代理无需额外调整。公共中间件仅把明确标记的开放视图交由其专用鉴权装饰器处理，内部入口认证不变。前端通过新增的 `managementLinks` 插件契约注册后台导航。

新增数据包括密钥标识/摘要、类型、失效时间、绑定账户、授权应用/表单/操作、状态、创建和撤销信息，以及调用审计。模型约束保证永久密钥无到期时间、临时密钥有到期时间。管理写入需要事务和审计，授权关系不能依赖前端校验。

限流使用 MySQL 事务与密钥行锁，按密钥建立 60 秒窗口，默认 60 次，允许配置 1—60000 次；支持多个 Web 进程，不引入 Redis。调用审计覆盖管理操作、读取和拒绝请求，记录密钥标识、调用账户、路径/方法、应用/表单、请求标识、时间、结果、直接连接 IP 及耗时，不记录密钥原文、Authorization、查询参数或完整业务数据。开放只读 POST 不写入原内部操作日志，也不触发业务缓存失效。后台展示最近 200 条审计；本次不自动清理历史日志，运维应结合调用规模安排备份与保留策略。

迁移为 `erp_open_api.0001_initial`，新增密钥、表单授权、审计三张表及约束，不修改历史迁移、动态业务表或现有数据。插件没有初始化数据包，不自动生成实际密钥，也不自动授予调用账户权限。

部署顺序：

1. 使用当前代码运行 `python backend/manage.py migrate`，与同次发布的其他模型变更一并核对迁移计划。仅更新此插件时可运行 `python backend/manage.py migrate erp_open_api`，再重复执行检查无待执行操作。
2. 在 `frontend/` 运行 `npm run build`，部署配套前端构建，重启 Web 进程。
3. 默认发现模式会启用新插件；固定插件清单或部署状态文件的环境，需按[插件接入约定](plugins.md)将 `open_api` 纳入部署计划、预检并启用，不能仅修改前端列表。
4. 创建或选取专用非管理员账户，在现有“角色与权限”中授予目标应用及表单的查看权限。
5. 系统管理员进入“开放接口”，选择密钥类型、接口能力、应用和表单后生成密钥，复制原文并用“验证调用”检查。
6. 外部系统先查询 `/applications/` 和相应 `/tables/`（密钥需勾选相应能力），再查询授权记录。仅申请 `records.read` 的系统需由管理员提供授权 ID。
7. 部署域名使用 HTTPS，代理保留 Authorization 头，确认允许域名、监听地址、防火墙及目标网络可以访问实际 `/api/` 地址。不要把私有文件目录直接映射为公网资源。

回退可先停用/撤销密钥，再通过插件部署流程停用 `open_api` 并重启；保留新增表与审计，避免删除已发放凭据和历史记录。恢复时重新检查插件状态、构建版本、迁移及密钥授权。已有在途请求不由撤销动作强制取消。

## 9. 验证

- 永久密钥无自动到期；临时密钥到期边界、时区、缺失到期时间和非法类型组合均有后端验证。
- 覆盖缺失、伪造、停用、撤销、过期密钥，停用账户和密钥轮换；原文只显示一次，列表和日志不泄露密钥。
- 覆盖未授权接口/方法、跨应用和跨表单访问、共享撤销、插件停用及查询中间接读取其他资源的情况。
- 无 Cookie 也可通过有效密钥调用开放接口；Cookie 不能代替密钥；密钥不能访问内部管理接口；原有会话和 CSRF 流程继续正常。
- 验证只读 POST 不发生业务写入、多进程限流、分页上限、审计与统一错误结构；未来开放写入前增加幂等、事务和并发验证。
- 使用独立 MySQL 测试库验证空库迁移、已有库升级和重复迁移；本插件没有初始化数据变更。完成后端权限测试、检查与前端构建，并对照 OpenAPI 和调用示例。

本次已执行：72 项后端测试全部通过（包含独立 MySQL 库上的核心回归、多连接限流及真实浏览器/独立 HTTP 客户端验收）；34 项前端测试及生产构建通过；Django check、迁移一致性、插件边界和插件启停路由检查通过。已验证空测试库迁移，并在本地开发库执行新增插件迁移及重复执行检查。

浏览器验收通过 `ERP_BROWSER_URL/ERP_PLAYWRIGHT_MODULE/ERP_BROWSER_EXECUTABLE` 配置，使用 Django LiveServer。未在生产域名上发起公网连通性测试，最终网络可达性需在目标部署环境确认。


## 10. 免登录表单收集

该能力由基础平台提供，与只读 API 密钥入口独立。配置界面位于应用设计 → 应用功能 → 表单外链。所有配置接口继续使用 Session、CSRF 和 `project_id`，校验应用及具体表单设计范围；仅允许发布本应用归属的普通表单。

| 方法 | 路径（省略 `/api/pipecloud/`） | 行为 |
| --- | --- | --- |
| GET | `platform/form-collections/?project_id=ID` | 返回有查看和设计权限的表单外链 |
| POST | `platform/form-collections/?project_id=ID` | `{table_id,name,expires_at}` 创建，日期为带时区 ISO 或 null |
| PATCH | `platform/form-collections/<id>/?project_id=ID` | `{revision,enabled}` 并发安全地启停 |
| GET | `platform/form-collections/public/<uuid>/` | 匿名取得当前可填写结构、布局、说明，不返回任何记录 |
| POST | `platform/form-collections/public/<uuid>/` | `{schemaRevision,values,request_key}` 仅新增，成功只返回 `{submitted:true}` |

公共入口由单独的视图标记放行匿名请求，其他业务接口仍要求登录。访客也须先从 `accounts/csrf/` 获取 CSRF 令牌并保留 Cookie。外链停用、到期、创建人撤权或账户失效后返回 403；非法值或旧表结构返回 400。相同外链及请求 UUID 的成功重试不会重复写入。字段支持范围、权限和部署说明见[表单外链](forms.md#collection-links)。
