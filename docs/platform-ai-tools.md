# 插件 AI 工具与操作计划

## 助手启动与排查

未配置 `PIPECLOUD_AI_API_KEY` 时，助手使用本地指南模式。通过普通 HTTP 访问内网地址时，浏览器可能不提供 `crypto.randomUUID()`，系统会改用 `crypto.getRandomValues()` 生成会话标识。建议使用 HTTPS 保护登录信息和问答内容。

如果出现“assistant 功能显示失败”，在浏览器开发者工具的控制台中查找 `[CMS plugin: assistant]`，可查看失败阶段和原始异常。排查时请勿公开密钥、会话信息或业务内容。

Plugin.ai_tools 是可信插件的工具注册契约。名称须为 `<plugin_id>_<name>`，声明 description、parameters、mode、authorize、handler；write 还需 prepare。回调路径必须属于自身插件，预检检查可调用性。parameters 是给模型的 JSON Schema 提示，不能替代后端 authorize 的参数与权限校验。所有工具调用复用实际 Context(user,project)，要求 assistant.use；具体资源权限仍由各工具服务校验。

read 工具直接返回真实服务结果。write 工具在模型调用时只运行 prepare，并在 ToolPlan 中记录参数、基线、用户/应用、插件代码版本与契约指纹，返回可审阅计划。模型工具列表里没有确认工具；仅用户界面通过 CSRF 保护的 POST `/api/pipecloud/platform/ai/plans/<id>/confirm/?project_id=...` 确认。

确认时锁计划行，验证用户和应用、30 分钟有效期、插件启用/版本、实时权限，再重新运行 prepare 比较基线；变化则拒绝执行。handler、计划成功状态与结果在同一事务中提交。重复确认已执行计划返回原结果，不重复写入。插件不能在 prepare/authorize 内产生外部副作用；原子性只覆盖数据库事务，外部系统操作须自行保证幂等。参数、基线与结果限制为 64 KiB JSON 对象，大内容用文件服务。

看板提供三个工具：dashboard_read_metrics 读取配置及统计；dashboard_plan_metrics 接收 widgets，生成替换看板配置的计划；dashboard_plan_page 创建新的看板菜单及组件，保留其他页面。计划记录看板、菜单和来源表结构版本，确认时重新校验。组件支持普通指标、文本及已注册业务组件。PipeCloud 另注册 pipecloud_analytics_catalog 与 pipecloud_analytics_query，让助手先读取指标目录、预览真实施工统计，再准备方案。

助手插件版本 2.2.4，action_plan SSE 事件驱动预览和确认按钮。工具计划沿用 erp_platform.0015 模型。Header 的 AI 按钮打开助手并传递当前应用和页面上下文。左侧聊天列表支持新建、搜索、切换和删除，按账号保存最多 20 个会话；达到上限需先删除会话，不自动丢弃历史。界面参考图纸标识识别系统：左侧会话列表显示标题、消息数和搜索，右侧使用头像与正文并列的消息布局；参考资料折叠展示，可复制回答并跳回最新消息。常见问题仅在空会话显示，采用两列紧凑短行，支持逐项或整组换题，长问题通过悬停提示阅读全文，点击填入一体式输入框。移动端会话列表可展开并点击遮罩收起。应用切换会终止旧请求并清除未确认草稿。取消计划通过 POST `/api/pipecloud/platform/ai/plans/<id>/cancel/?project_id=...` 持久取消，取消后不能再确认；确认和取消均检查账号、应用与 CSRF。

建表工具 get_business_tables 先读取当前用户可访问的表单目录，指定 table_id 再读取字段；design_business_table 生成签名草稿，展示字段与约束，用户确认后才建表。支持平台已有文本、整数、金额、日期时间、枚举、JSON、附件等字段类型，后端统一验证。读取要求 form.view，设计要求 form.design、form.ai 和完整设计范围，不因能打开 AI 助手而扩大权限。

知识库由 `docs/assistant-knowledge.json` 与服务端路径白名单共同限定，覆盖 docs 根目录 19 份当前功能文档，包括账号会话、权限、表单、看板、插件、文件、任务和部署。临时开发计划和历史验收记录不进入知识库。助手先搜索章节，再按返回的文档/章节编号读取；回答引用可直接打开原章节。未配置模型时仅提供本地指南检索，不能执行自然语言 agent 操作。聊天 Markdown 使用 Vue 文本节点渲染，不插入原始 HTML。

自动验证覆盖真实表结构读取、原生字段建表草稿、看板新页面与文本、菜单冲突、重复确认、持久取消、聊天账号隔离及知识引用。浏览器验收连接真实 Django/MySQL，检查会话切换、文档引用和看板设计。外部模型响应可用受控替身验证工具循环；这不能证明真实外部模型服务可用，部署后仍需配置并验证实际模型。

聊天 context 可带 `locale`，仅接受 `zh-CN` 和 `en-US`，默认中文。模型按界面语言回答，用户明确指定语言时尊重其选择；工具权限和写入确认规则不变。本地指南以界面语言显示说明，文档摘录保留原文；常见英文功能关键词会映射到中文文档检索词。助手颜色跟随 CMS 主题，布局参考不会引入独立的配色方案。

## 多窗口会话保存

执行迁移 `pipecloud.0013_assistant_history_revision` 后，会话读取接口返回账号范围 `storageScope` 和版本 `revision`。保存时将范围放入 `X-Assistant-Owner`，PUT 请求发送版本、完整会话顺序 `order` 和发生变化的会话 `changes`。切换已保存的会话不会写入。流式内容按浏览器绘制帧更新，停止或切换时保留已接收内容。

服务器加锁核对版本后合并变更，仍按账号在一个 JSON 字段保存完整历史。另一个窗口先保存时，当前窗口收到 HTTP 409 并停止自动保存。请先复制尚未保存的内容，再刷新获取最新记录。前后端应同步更新，旧版客户端不能覆盖已带版本的历史。
