# CMS

## Docker 快速启动

```sh
python scripts/create_docker_env.py
docker compose --env-file .env.docker up -d --build
```

访问 http://127.0.0.1:8080，管理员凭据保存在本机 `.env.docker`。部署使用独立数据库，不自动导入开发库。服务、备份、更新与 HTTPS 配置见 [Docker 部署](docs/docker.md)。

支持在后台拖拽调整应用顺序；预制深度应用可直接选择有权限的来源应用文件，无需重复导入 PCF/IDF。共享解析器与计算流程见 [预制深度](docs/prefab-depth.md)。

CMS 是以业务表、表单搭建、审批和角色权限为核心的管理系统，采用 Vue 3 + Vite + Vuetify、Django 6 和 MySQL。通过插件化单体组织功能，支持在已有应用中按需启用 PipeCloud 管道施工能力。

仓库：[windsky63/CMS](https://github.com/windsky63/CMS)。插件开发与接入约定见 [docs/plugins.md](docs/plugins.md)，项目协作约定见 [AGENTS.md](AGENTS.md)。

功能模块和常见问题统一从 [项目功能文档](docs/README.md) 查阅；账号多设备登录、退出及修改密码的影响见 [账号与登录会话](docs/application-access.md#sessions)。开发计划及历史验收另见 [开发过程资料](docs/development/README.md)。

## 当前功能

- 应用与菜单：独立管理应用、业务表和数据，支持多级菜单、搜索、拖动调整及按需共享表单。
- 表单与列表：字段和控件设计、服务端类型/必填/唯一性校验、关联与联动、主子表、列表展示、业务规则、记录历史和回收站。
- Excel 建表：在“应用 → 设计 → Excel 建表”上传 `.xlsx`，选择工作表和表头行，预览并调整字段及控件；默认同时导入数据，也可仅创建结构。详见 [Excel 建表](docs/forms.md#excel)。
- 注册与权限：新注册账号自动获得默认角色，初始无业务访问；管理员可按应用、层级和具体表单配置角色范围，已有用户同步继承角色变化。详见 [应用与权限](docs/application-access.md)。
- 应用删除：按独立权限永久删除，先展示影响清单并输入名称确认，阻止跨应用受保护引用；物理表和文件清理支持失败重试。
- 审批：流程设计、条件与并行节点、审批/抄送、负责人选人、提醒与事务写回；在途记录受写入保护。详见 [审批规则](docs/platform-approval-rules.md)。
- 操作教程：独立插件提供基础平台和 PipeCloud 的逐步引导，只允许操作当前组件和教程浮层；示例应用与练习数据仅存在于浏览器内存，不显示在真实应用列表，退出即丢弃；参见 [引导式教程](docs/tutorials.md)。
- 公共能力：组织与字典、私有文件与版本、MySQL 任务队列、定时调度、通知、指标看板，以及需用户确认的 AI 操作计划。
- PipeCloud：作为应用可选功能，按业务层级装载标准表单，接入初始化、到货与库存、材料匹配、排产、施工计划执行与滚动、IDF/PCF 解析、三维展示及导出。详见 [接入说明](docs/pipecloud-integration.md) 和 [业务升级](docs/pipecloud-integration.md#maintenance)。

字段级、行级权限不在当前建设范围。PipeCloud 业务页面目前面向桌面浏览器。AI 外部模型需自行配置服务，未配置时使用本地指南。

## 开发环境

- Python 3.12 或更新版本。
- Node.js 20.19+（20 系列）或 22.12+。
- MySQL 8；开发者使用各自的开发库，测试使用独立 MySQL 测试库。

Windows 可双击 `start-dev.cmd`。

Windows 下需要重装前端依赖时，启动器会先核对并停止本项目正在运行的 Vite，释放原生模块占用，再执行安装；正常启动会重新启动前端。绝对路径启动按项目目录识别；使用 `node node_modules/vite/bin/vite.js` 等相对路径启动时，额外核对进程加载的原生模块确实位于本项目，避免误停其他项目。`--setup` 只准备依赖，安装后需再运行 `start-dev.cmd`。依赖已同步时复用现有前端进程，`--check` 不停止进程或安装依赖。

首次准备依赖：

```powershell
.\start-dev.cmd --setup
Copy-Item backend/.env.example backend/.env
```

编辑本机 `backend/.env`，设置 MySQL 连接及管理员用户名、强密码。示例文件不包含实际凭据；不要提交 `.env`。

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py init_erp
.\.venv\Scripts\python.exe manage.py init_admin
```

然后在根目录运行：

```powershell
.\start-dev.cmd
```

前端默认 `http://127.0.0.1:5174`，后端默认 `http://127.0.0.1:8001`。启动器在同一个终端管理前后端、事件处理和任务进程，检查并复用已有服务。`--check` 只检查配置、依赖和迁移；`--setup` 只准备依赖。启动脚本不会自动执行迁移或启动 MySQL。

手动启动时分别运行：

```powershell
# backend/，先激活 .venv
python manage.py runserver 127.0.0.1:8001
python manage.py process_events --watch
python manage.py job_worker --watch

# frontend/
npm ci
npm run dev
```

管理员凭据沿用 `ERP_ADMIN_USERNAME`、`ERP_ADMIN_PASSWORD`、`ERP_ADMIN_EMAIL`；启动时同步为本机配置。AI 凭据沿用 `PIPECLOUD_AI_API_KEY` 等配置，不能放入 `VITE_` 变量。

## 更新与数据库

拉取新代码后执行：

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py init_erp --check
.\.venv\Scripts\python.exe manage.py init_erp
```

前端依赖变化后运行 `npm ci`，重新构建前端并重启后端及工作进程，使插件版本一致。生产部署应守护事件和任务进程，并按 [插件开发文档](docs/plugins.md) 完成预检。

初始化配置为 `backend/initial_data/` 下的版本化 JSON，重复执行只补齐缺失内容，不覆盖既有结构和业务数据。结构或存量数据转换使用独立升级流程，Git 不同步本机数据库。

CMS 更名保留已有数据库表、Django app label、`/api/pipecloud/` API、`ERP_*` 配置键、浏览器偏好键及 `init_erp` 命令，避免破坏现有部署。默认初始化文件仍为 `initial_data/erp.json`，其历史空间名“ERP开发空间”也继续保留；应用可在界面中自行命名。

## 目录

```text
backend/
  backend/             Django 配置
  pipecloud/           兼容保留的核心模型、表单服务和迁移
  platform_core/       公共契约、权限、文件、任务、数据服务
  plugins/             listing、approval、dashboard、assistant、notifications、pipecloud
  initial_data/        版本化初始化配置
frontend/src/
  components/          公共界面组件
  platform/            前端插件契约及公共能力
  plugins/             各插件页面、设计页签与业务界面
  views/               登录、应用、表单设计及后台管理
docs/                  当前功能模块、接口和运行说明
  development/         临时开发计划、设计草案与历史记录
scripts/               开发启动、插件与协作检查
```

## 验证

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test pipecloud platform_core plugins --keepdb --noinput
.\.venv\Scripts\python.exe manage.py check_plugin_boundaries
```

```powershell
cd frontend
npm run test:plugins
node --test tests/applicationMenu.test.mjs
npm run build
```

浏览器集成测试按需设置 `ERP_BROWSER_URL`、`ERP_PLAYWRIGHT_MODULE` 和 `ERP_BROWSER_EXECUTABLE`，使用 Django LiveServer 与独立 MySQL 测试库。GitHub Actions 运行后端、迁移重复执行、插件边界/版本/组合检查和前端构建。

表单模板支持独立设计、从现有表单保存，以及跨应用快速建表，详见 [表单模板](docs/forms.md#templates)。初始化预设角色可以继续编辑，新用户默认角色可在后台配置，详见 [应用与权限](docs/application-access.md)。

外部系统可使用后台“开放接口”生成的永久或临时密钥，读取明确授权的表单结构及数据。需先执行 `python backend/manage.py migrate erp_open_api`，构建前端并启用 `open_api` 插件；调用方式、权限范围及 OpenAPI 下载见[后端接口与对外接入](docs/backend-api.md)。
