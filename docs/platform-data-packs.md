# 插件声明式数据包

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
