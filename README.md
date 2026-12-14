# 通用 ERP 基础框架

从原项目提取的独立开发基础，沿用 Vue 3 + Vite + Vuetify + Vue Router、Django + MySQL 的前后端分离架构。原项目不受影响。

## 已提供能力

- 用户登录、退出、修改密码，管理员管理用户。
- 业务空间与空间级角色权限；不同空间的表、记录、关联和AI草稿隔离。
- 数据库 / 自定义业务表：字段设计、唯一键、必填校验、记录增删改查、表间关联、版本冲突检测，动态数据库表存储。
- 通用数据看板：展示当前空间各业务表记录数量和字段数量，支持柱状图、汇总和刷新；不绑定行业指标。
- AI：本地文档检索、可配置的模型流式回答、辅助建表草稿和确认创建；后端保留按用户隔离的会话持久化API。
- Django Admin、操作审计、CSRF保护、独立初始迁移。

不包含管段校验、IDF/PCF解析、预制、焊口、排产、材料匹配及相关定时任务。原先行业看板的可视化编辑器没有搬入，当前看板为通用数据概览，后续可接入业务指标和布局设计。

## 启动

需要 Python 3.12+（Django 6）、Node.js 20.19+（20 系列）或 22.12+，以及已运行的 MySQL。

双击根目录 `start-dev.cmd` 会自动创建后端虚拟环境、检查并安装前后端依赖，再检查 MySQL 配置及迁移状态，最后打开前后端终端和浏览器。Python、Node.js 和 MySQL 本身需要提前安装。

首次使用可先运行 `start-dev.cmd --setup` 只准备依赖，再复制 `backend/.env.example` 为 `backend/.env` 并填写 MySQL 连接信息及 `ERP_ADMIN_USERNAME`、`ERP_ADMIN_PASSWORD`（可选 `ERP_ADMIN_EMAIL`），创建数据库后执行迁移。启动脚本会自动创建初始管理员，无需交互式设置。以下为手动准备及启动方式：

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，使用单独创建的 erp_base MySQL 空库；不要连接原项目数据库。
python manage.py migrate
python manage.py init_admin
python manage.py runserver 127.0.0.1:8001
```

开发和测试统一使用 MySQL。管理员明文凭据保存在本地 `.env`，数据库只保存密码哈希，示例不提供默认密码。启动时创建不存在的管理员，并将已有管理员密码同步为 `.env` 配置；因此修改 `.env` 后重新启动即可更新密码，在页面修改密码后也需同步更新 `.env`。新建账号密码需通过 Django 强度检查。若用户名被普通用户或停用账号占用则报错。`--check` 只报告密码差异，不修改账号。

另开终端：

```powershell
cd frontend
npm ci
npm run dev
```

前端默认端口 5174，代理至 8001。登录后由管理员创建业务空间、角色、用户并分配权限，再开始设计业务表。

脚本统一使用 `backend/.venv/Scripts/python.exe`。缺少虚拟环境时，使用 PATH 中的 Python 3.12+ 或 Windows Python 启动器创建。关闭服务请在各终端按 `Ctrl+C`。

`start-dev.cmd --check` 只检查依赖、配置和 MySQL 迁移状态，不安装依赖或启动服务；`--setup` 自动准备依赖后退出，不要求数据库配置。正常启动自动执行 `pip install -r requirements.txt` 检查并补齐后端依赖；前端清单、锁文件、Node 版本变化或依赖缺失时执行 `npm ci`。任何安装或检查失败都会停止启动。脚本不会自动启动 MySQL 或执行数据库迁移；服务是否启动成功请查看各自终端输出。前端固定使用 5174 端口，端口被占用时会报错。

项目开发与 GitHub 协作约定见根目录 [AGENTS.md](AGENTS.md)。

## 架构与扩展

```text
frontend/src/
  api/         HTTP和流式客户端
  components/  通用界面组件
  services/    客户端状态
  views/       账号、自建表、看板、AI
  router/      路由与登录守卫
backend/
  backend/     Django配置、环境变量
  pipecloud/
    views/     控制器
    services/  权限、存储、AI、业务服务
    models.py  通用模型
    migrations/ 独立初始迁移
```

为兼容提取的模块，内部暂沿用 `pipecloud` 包名、`/api/pipecloud/` API前缀和 `Project` 模型名；Project现在代表通用业务空间，不含管道领域字段。MySQL库默认 `erp_base`，浏览器空间选择缓存也与原项目隔离。

新增采购、销售、库存、财务等模块时，在服务层实现领域逻辑、视图层暴露API，再添加前端页面与权限码。外部工具通过API适配器集成；本次没有预置具体第三方连接、采购销售业务或多租户企业隔离承诺。业务空间属于授权与数据分组边界。

AI密钥仅配置在 `backend/.env` 的 `PIPECLOUD_AI_API_KEY`，可另配 `PIPECLOUD_AI_API_URL` 与 `PIPECLOUD_AI_MODEL`，不放入VITE变量。知识入口是 `docs/assistant-knowledge.json`，仅检索批准文档。AI生成的建表草稿需用户确认才落库。

## 数据初始化与团队同步

在 `backend` 目录使用项目虚拟环境执行：

```powershell
python manage.py migrate
python manage.py init_erp --check
python manage.py init_erp
```

默认读取 `backend/initial_data/erp.json`，当前只创建“ERP开发空间”，没有预置业务表、账号或角色授权。使用已有唯一名称的空间会复用它；重名空间会报错。请由管理员在页面中管理用户和空间角色。

自定义配置示例（含供应商、采购单关联和演示数据，按依赖顺序自动初始化）：

```powershell
python manage.py init_erp --config initial_data/example.json --check
python manage.py init_erp --config initial_data/example.json
# 可用 --project "本地联调空间" 覆盖目标空间名称
```

配置格式参考 `initial_data/example.json`：`format_version` 为文件格式版本（当前为 1），`project` 为空间名称，`tables` 定义表名、字段和可选基础数据。`reference.table` 使用同一配置内的目标表名，`reference.field` 指向同类型唯一字段，不使用本地 ID。提供 `rows` 时，`seed_key` 必须指定必填唯一字段，用于识别重复数据。关联必须无环，目标表与目标数据先创建。

团队新增必需的动态业务表或基础数据时，更新对应 JSON 并随代码提交；其他开发者拉取后执行 `migrate` 和对应的 `init_erp --config ...`。在默认初始化中需要的定义写入 `erp.json`；演示配置不自动执行。

相同内容重复执行会跳过；已有结构或相同 `seed_key` 的数据不一致时会报错，不自动覆盖。工具不负责表结构升级、删除或同步用户业务记录，字段升级需单独提供升级方案。运行时应停止对目标空间的其他写入。MySQL 建表不能整体回滚，中途失败可能保留已创建的内容，排除错误后可重试。`--check` 校验配置和已有内容，不执行写入，也不能替代真实数据库执行验证。

## 验证

```powershell
cd backend
python manage.py check
python manage.py test pipecloud.tests
cd ../frontend
npm run build
```

自动测试使用独立测试数据库；不导入原项目数据。当前看板为基础概览，AI界面为单轮问答，历史会话API保留供后续界面扩展。

## 前台首页与应用

- 登录成功后默认进入 `/home`，首页展示当前账号可访问的“全部应用”。点击应用后进入该应用的业务表。
- 原工作区/业务空间在产品界面统一称为“应用”。沿用 `Project` 数据、`/projects/` API 和原角色授权关系，不执行数据迁移或重建已有数据。
- 前台包含首页、业务表、数据看板和 AI 助手；右上角账号按钮进入 `/management` 后台。后台提供应用管理、用户管理、应用权限和角色管理，并可返回前台。
- 常用应用与看板快捷入口按账号保存在当前浏览器中；应用列表仍由服务端按权限返回。
- 首页流程、消息模块目前显示未接入提示，待审批和消息接口实现后接入真实数据。快速新增入口先进入应用业务表，再选择表新增记录。
