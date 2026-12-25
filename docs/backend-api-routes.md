# 后端接口路由声明清单

核对日期：2026-12-24。由当前工作区 URL 源码静态提取，包含未提交代码；不是线上可用性或密钥开放承诺。调用方式与开放边界见[后端数据接口与对外开放方案](backend-api.md)。

除根路由外，表内路径均为声明文件中的相对路径。`pipecloud/urls.py` 和插件路由挂在 `/api/pipecloud/`；`platform_core` 各路由文件的完整前缀以根路由 include 声明为准。插件停用后不注册其业务路由。

清单保留 `path` 的类型参数和 `re_path` 的完整正则；正则分发覆盖的具体业务动作还需查看对应处理函数，不能视为已经逐项定义的稳定外部接口。HTTP 方法、参数和权限以视图与服务校验为准；常用数据接口的这些信息已在主文档展开。

## `backend/backend/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path | `api/pipecloud/platform/form-collections/` | `include('platform_core.form_collection_urls')` |
| path（第 25 行） | `api/pipecloud/platform/form-templates/` | `include('platform_core.template_urls')` |
| path（第 26 行） | `health/` | `readiness` |
| path（第 27 行） | `api/pipecloud/platform/ai/plans/<int:plan_id>/confirm/` | `confirm_plan` |
| path（第 28 行） | `api/pipecloud/platform/directory/` | `include('platform_core.directory_urls')` |
| path（第 29 行） | `api/pipecloud/platform/jobs/` | `include('platform_core.job_urls')` |
| path（第 30 行） | `api/pipecloud/platform/files/` | `include('platform_core.file_urls')` |
| path（第 31 行） | `api/pipecloud/platform/data/` | `include('platform_core.data_urls')` |
| path（第 32 行） | `api/pipecloud/platform/forms/<int:table_id>/sharing/` | `form_sharing` |
| path（第 33 行） | `api/pipecloud/platform/plugins/<slug:plugin_id>/configuration/` | `configuration` |
| path（第 34 行） | `api/pipecloud/platform/plugins/manage/` | `management` |
| path（第 35 行） | `api/pipecloud/platform/plugins/` | `catalog` |
| path（第 36 行） | `admin/` | `admin.site.urls` |
| path（第 37 行） | `api/pipecloud/` | `include('pipecloud.urls')` |

## `backend/pipecloud/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 6 行） | `projects/<int:project_id>/plugins/` | `features` |
| path（第 7 行） | `projects/<int:project_id>/plugins/<str:plugin_id>/enable/` | `features` |
| path（第 8 行） | `projects/<int:project_id>/application/` | `application.layout` |
| path（第 9 行） | `accounts/session/` | `account_views.session` |
| path（第 10 行） | `accounts/register/` | `account_views.register` |
| path（第 11 行） | `accounts/csrf/` | `account_views.csrf_token` |
| path（第 12 行） | `accounts/roles/default/` | `account_views.registration_default` |
| path（第 13 行） | `accounts/roles/` | `account_views.roles` |
| path（第 14 行） | `accounts/me/` | `account_views.account` |
| path（第 15 行） | `accounts/users/` | `account_views.users` |
| path（第 16 行） | `business-tables/` | `business_table_views.tables` |
| path（第 17 行） | `business-tables/target-options/` | `business_table_views.target_options` |
| path（第 18 行） | `business-tables/<int:table_id>/` | `business_table_views.table_detail` |
| path（第 19 行） | `business-tables/<int:table_id>/rows/` | `business_table_views.rows` |
| path（第 20 行） | `business-tables/<int:table_id>/rows/<int:row_id>/` | `business_table_views.row_detail` |
| path（第 21 行） | `business-tables/<int:table_id>/rows/<int:row_id>/links/` | `business_table_views.linked_records` |
| path（第 22 行） | `projects/` | `core.spaces` |
| path（第 23 行） | `projects/order/` | `core.order_spaces` |
| path（第 24 行） | `projects/<int:project_id>/` | `core.space` |
| path（第 25 行） | `projects/<int:project_id>/deletion/` | `core.deletion_preview` |

## `backend/platform_core/data_urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `tables/<int:table_id>/upgrades/` | `views.schema_plans` |
| path（第 6 行） | `tables/<int:table_id>/upgrades/<int:plan_id>/apply/` | `views.apply_schema` |
| path（第 7 行） | `tables/<int:table_id>/master-detail/` | `views.master_detail` |
| path（第 8 行） | `tables/<int:table_id>/query/` | `views.records` |
| path（第 9 行） | `tables/<int:table_id>/batch/` | `views.batch_records` |
| path（第 10 行） | `tables/<int:table_id>/batch-delete/` | `views.batch_delete` |
| path（第 11 行） | `tables/<int:table_id>/capabilities/` | `views.capabilities` |
| path（第 12 行） | `tables/<int:table_id>/behavior/` | `views.behavior` |
| path（第 13 行） | `tables/<int:table_id>/trash/` | `views.trash` |
| path（第 14 行） | `tables/<int:table_id>/rows/<int:row_id>/history/` | `views.history` |
| path（第 15 行） | `tables/<int:table_id>/rows/<int:row_id>/restore/` | `views.restore` |
| path（第 16 行） | `tables/<int:table_id>/rows/<int:row_id>/purge/` | `views.purge` |
| path（第 17 行） | `tables/<int:table_id>/rows/<int:row_id>/actions/<slug:action_id>/` | `views.action` |

## `backend/platform_core/directory_urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `` | `views.catalog` |
| path（第 5 行） | `picker/` | `views.picker` |
| path（第 6 行） | `departments/` | `views.departments` |
| path（第 7 行） | `departments/<int:department_id>/` | `views.department` |
| path（第 8 行） | `members/<int:user_id>/` | `views.person` |
| path（第 9 行） | `dictionaries/` | `views.dictionaries` |
| path（第 10 行） | `dictionaries/<int:dictionary_id>/` | `views.dictionary` |

## `backend/platform_core/file_urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `retention/` | `views.retention` |
| path（第 6 行） | `uploads/` | `views.start_upload` |
| path（第 7 行） | `uploads/<uuid:session_id>/` | `views.upload_chunk` |
| path（第 8 行） | `uploads/<uuid:session_id>/complete/` | `views.finish_upload` |
| path（第 9 行） | `` | `views.collection` |
| path（第 10 行） | `<int:file_id>/` | `views.detail` |
| path（第 11 行） | `<int:file_id>/content/` | `views.content` |
| path（第 12 行） | `<int:file_id>/restore/` | `views.restore` |
| path（第 13 行） | `<int:file_id>/references/` | `views.reference` |

## `backend/platform_core/job_urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `imports/<int:run_id>/start/` | `views.bulk_start` |
| path（第 6 行） | `imports/inspect/` | `views.import_inspect` |
| path（第 7 行） | `` | `views.collection` |
| path（第 8 行） | `schedules/` | `views.schedules` |
| path（第 9 行） | `schedules/<int:schedule_id>/` | `views.schedule_detail` |
| path（第 10 行） | `<int:job_id>/` | `views.detail` |
| path（第 11 行） | `<int:job_id>/cancel/` | `views.cancel` |
| path（第 12 行） | `<int:job_id>/retry/` | `views.retry` |

## `backend/platform_core/template_urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `` | `views.collection` |
| path（第 4 行） | `<int:template_id>/` | `views.detail` |
| path（第 5 行） | `<int:template_id>/create/` | `views.create` |

## `backend/plugins/approval/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `workflows/definitions/` | `workflows.definitions` |
| path（第 5 行） | `workflows/instances/` | `workflows.instances` |
| path（第 6 行） | `workflows/instances/<int:instance_id>/` | `workflows.detail` |

## `backend/plugins/assistant/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `business-tables/apply-proposal/` | `apply_proposal` |
| path（第 6 行） | `assistant/status/` | `assistant_views.status` |
| path（第 7 行） | `assistant/chat/` | `assistant_views.chat` |
| path（第 8 行） | `assistant/document/` | `assistant_views.document` |
| path（第 9 行） | `assistant/conversations/` | `assistant_views.conversations` |
| path（第 10 行） | `assistant/balance/` | `assistant_views.balance` |

## `backend/plugins/dashboard/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `projects/<int:project_id>/data-dashboard/board/` | `board_views.board` |
| path（第 6 行） | `projects/<int:project_id>/data-dashboard/board/drill/` | `board_views.drill` |
| path（第 7 行） | `projects/<int:project_id>/data-dashboard/board/history/` | `board_views.history` |
| path（第 8 行） | `projects/<int:project_id>/data-dashboard/` | `core.dashboard` |

## `backend/plugins/listing/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 5 行） | `projects/<int:project_id>/excel-forms/` | `excel_views.preview` |
| path（第 6 行） | `projects/<int:project_id>/excel-forms/<int:plan_id>/` | `excel_views.detail` |
| path（第 7 行） | `projects/<int:project_id>/excel-forms/<int:plan_id>/confirm/` | `excel_views.confirm` |
| path（第 8 行） | `projects/<int:project_id>/forms/<int:table_id>/presentation/` | `application.presentation` |

## `backend/plugins/notifications/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 3 行） | `notifications/` | `inbox` |

## `backend/plugins/open_api/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 6 行） | `open-api/keys/` | `views.keys` |
| path（第 7 行） | `open-api/keys/<uuid:key_id>/` | `views.key_detail` |
| path（第 8 行） | `open-api/keys/<uuid:key_id>/rotate/` | `views.rotate` |
| path（第 9 行） | `open-api/options/` | `views.options` |
| path（第 10 行） | `open-api/audit/` | `views.audit` |
| path（第 11 行） | `open-api/schema/` | `views.schema` |
| path（第 12 行） | `open-api/v1/applications/` | `views.external_applications` |
| path（第 13 行） | `open-api/v1/applications/<int:project_id>/tables/` | `views.external_tables` |
| path（第 14 行） | `open-api/v1/applications/<int:project_id>/tables/<int:table_id>/` | `views.external_table` |
| path（第 15 行） | `open-api/v1/applications/<int:project_id>/tables/<int:table_id>/query/` | `views.external_query` |
| path（第 16 行） | `open-api/v1/openapi.json` | `views.external_schema` |

## `backend/plugins/pcf_idf/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `pcf_idf/jobs/<int:job_id>/result/` | `views.result` |
| path（第 4 行） | `pcf_idf/uploads/` | `views.upload` |
| path | `pcf_idf/sources/files/` | `views.source_files`，列出有权读取的来源设计文件 |
| path | `pcf_idf/runs/` | `views.run`，通过来源文件引用提交解析 |

## `backend/plugins/pipecloud/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 7 行） | `pipecloud/field-upgrade/` | `field_upgrade` |
| path（第 8 行） | `pipecloud/models/publish/` | `publish_model` |
| re_path（第 9 行） | `^pipecloud/business/(?P<path>file-parser/(?:confirm&#124;preview)/&#124;uploads/(?:initialization-upload&#124;arrival-order)/&#124;(?:summary&#124;libraries&#124;initialization/stats&#124;cutting&#124;anti-corrosion&#124;welding&#124;material-locking&#124;arrival&#124;files&#124;schedule&#124;plans&#124;spools&#124;factory)/.*)$` | `operations` |
| path（第 14 行） | `pipecloud/` | `workspace` |
| path（第 15 行） | `pipecloud/<str:role>/` | `workspace` |
| re_path（第 16 行） | `^pipecloud/(?P<role>[A-Z][a-zA-Z0-9_]*)/(?P<action>create&#124;bind&#124;records)/$` | `workspace` |

## `backend/plugins/prefab_depth/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `prefab_depth/configuration/` | `views.configuration` |
| path（第 5 行） | `prefab_depth/sources/files/` | `views.source_files` |
| path（第 6 行） | `prefab_depth/runs/` | `views.run` |
| path（第 7 行） | `prefab_depth/uploads/` | `views.upload` |
| path（第 8 行） | `prefab_depth/jobs/<int:job_id>/result/` | `views.result` |

## `backend/plugins/tutorials/urls.py`

| 声明 | 路径 / 正则 | 处理函数或子路由 |
| --- | --- | --- |
| path（第 4 行） | `platform/tutorials/example/` | `example` |

合计 116 条 path/re_path 声明（包含 include 挂载，不等同于最终展开后的接口数量）。

补充：插件路由由 `platform_core.registry.urls()` 动态加入 `pipecloud.urlpatterns`；`/admin/` 是 Django 管理站点挂载，站点内部 URL 未在此展开。


## `backend/platform_core/form_collection_urls.py`

| 声明 | 相对路径 | 处理函数 |
| --- | --- | --- |
| path | 空路径 | `form_collection_views.manage`：GET / POST |
| path | `<int:link_id>/` | `form_collection_views.manage`：PATCH |
| path | `public/<uuid:token>/` | `form_collection_views.public`：匿名 GET / POST，保留 CSRF |

完整前缀为 `/api/pipecloud/platform/form-collections/`，详见[免登录表单收集](backend-api.md#10-免登录表单收集)。
