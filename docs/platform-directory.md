# 组织、人员与字典

入口统一在“个人菜单 → 后台管理”的左侧导航中，文件、任务和组织字典不再占用前台工具栏。旧 `/files`、`/tasks`、`/directory` 链接保留跳转，分别进入 `/management/files`、`/management/tasks`、`/management/directory`，查询参数与锚点保留。页面位置不改变访问权限，普通成员也可进入后台使用已有授权能力。

## 组织与人员

组织按应用隔离，以部门编码标识，支持最多 20 层、1000 个部门、负责人和每位应用成员的一个主要部门。应用成员来自现有 `UserProjectRole` 与系统管理员，不另建权限成员体系。加入部门不授予角色，移出部门也不撤销角色。组织仅用于业务选人，不参与字段或行权限。

查看目录复用 `project.view` 或 `form.view`，维护组织和成员归属使用 `project.edit`。负责人和新分配的成员必须为当前有效应用成员。存在子部门、成员或审批定义引用时，不能删除部门；层级移动校验循环和深度。角色撤销或账号停用后，旧部门归属可由管理者清理，不通过组织记录恢复权限。

原生人员字段 `type: "member"` 保存用户 ID，服务端验证其为表单所属应用的有效成员。界面支持服务端搜索，列表批量显示姓名。旧记录中的失效成员可保留并维护其他字段，新赋值仍禁止失效人员。共享可写表单的选人范围跟随原所属应用，不切换到消费应用；只读共享仍可显示记录中的人员名称，不开放整个原应用的选人目录。

## 字典

字典由稳定编码、名称与最多 500 个选项组成。选项包含稳定值 `key`、显示名称 `label`、启用状态 `active`。字典分跨应用公共与应用内两种，应用内可以使用相同编码而保持独立。公共字典由系统管理员维护，应用字典复用 `project.edit`；可访问应用目录的成员能读取当前应用和公共字典。

表单字段示例：

```json
{"key":"unit","label":"计量单位","type":"dictionary","dictionary":{"scope":"global","code":"units"}}
```

`scope: "application"` 解析为表单所属应用。共享表单继续使用原所属应用的字典，不使用消费应用的同名字典。配置保存时绑定字典的规范编码，不将本机自增 ID 写入共享配置。记录保存稳定选项值，列表和选择器展示显示名称；停用选项后，已有值可以保留，新赋值被后端拒绝。已被表单使用的字典不能删除或移除旧值，可停用旧选项；已有记录不能直接改绑另一个字典。

## 审批接入

审批插件版本为 `1.1.0`，前后端清单同步提升。节点保留指定人员，并增加“指定部门负责人”“发起人部门负责人”。动态选人使用应用部门编码或发起人的主要部门，在发起时解析负责人并固化到实例、待办中。之后修改负责人不改动在途审批。直接负责人未设置、失效或发起人未分配部门时明确拒绝发起，不自动越级到上级部门。现有指定人员节点及历史流程保持兼容。

## API、升级和验证

`/api/pipecloud/platform/directory/` 接口均携带访问应用 `project_id`：

- GET 根路径：部门树信息、分页成员，可用 `q` 搜索、`page` 翻页，每页 100 人。
- POST `departments/`、PATCH/DELETE `departments/<id>/`：部门维护；编码建立后不直接修改。
- PATCH `members/<user_id>/`：`department_id` 可为 null，使用当前 `revision` 控制并发。
- GET `picker/`：人员字段选人，携带 `table_id`、`field`、可选搜索词和已选人员。
- GET/POST `dictionaries/`、PATCH/DELETE `dictionaries/<id>/`：字典维护；更新使用完整编码、名称、选项和当前 `revision`。

组织、归属与字典写入有事务、版本和变更审计。升级执行 `python manage.py migrate`，新增 `erp_platform.0012` 创建四张公共表及唯一约束，不转换现有业务数据。没有预造企业部门、成员或业务字典，不向共享配置写本机用户 ID。

后端验证 `python manage.py test platform_core.test_directory pipecloud.test_workflows --noinput`。真实浏览器使用前面文件、任务测试相同的 `ERP_BROWSER_URL` 等环境配置，执行 `python manage.py test platform_core.test_directory_browser --noinput`：连接真实 Django 与 MySQL 测试库，验证部门、成员归属、字典、人员表单和部门负责人审批；不模拟接口。
