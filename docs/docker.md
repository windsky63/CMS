# Docker 部署

需要 Docker Engine / Docker Desktop 和 Docker Compose v2 或更新版本。在仓库根目录执行：

```sh
python scripts/create_docker_env.py
docker compose --env-file .env.docker up -d --build
docker compose --env-file .env.docker ps -a
python scripts/smoke_docker.py
```

访问 http://127.0.0.1:8080 。管理员用户名、密码保存在本机 `.env.docker` 的 `ERP_ADMIN_USERNAME`、`ERP_ADMIN_PASSWORD`。生成脚本拒绝覆盖已有文件，密码不会打印到日志；请妥善保存该文件，不要提交到 GitHub。

容器运行的是新建的独立 MySQL 数据库，不会自动导入 Windows 开发库或本机上传文件。迁移现有数据时，先备份原数据库及私有文件，再在停写期间导入目标库并复制对应文件；仅执行数据库 migration 不会搬运业务数据。

## 服务与存储

| 服务 | 用途 |
| --- | --- |
| mysql | MySQL 8.4，仅在容器网络开放 |
| initialize | 执行 migrate、init_erp、init_admin 和 collectstatic，成功后退出 |
| web | 非 root 用户运行 Django / Gunicorn |
| tasks | MySQL 任务队列工作进程，执行文件解析和预制深度计算 |
| events | 事件处理和定时任务调度 |
| frontend | 非 root Nginx，提供生产前端、静态文件和同源 API 代理 |

数据分别保存在 `mysql-data`、`private-media`、`plugin-state`、`static-files` 命名卷中。普通 `docker compose down` 保留数据；**不要对正式环境执行 `down -v`，它会删除业务数据库和文件卷**。Nginx 不挂载私有文件，下载必须经后端鉴权。

`.env.docker` 中可以调整 `CMS_HTTP_PORT`。修改端口或域名时同步修改 `DJANGO_CSRF_TRUSTED_ORIGINS`，允许的域名填写在 `DJANGO_ALLOWED_HOSTS`，两者均使用英文逗号分隔。默认仅绑定本机；需要外部访问时配置 `CMS_BIND_ADDRESS` 和主机防火墙。

例如通过服务器 IP 的 9000 端口直接访问时，将以下示意地址替换为真实地址：

```dotenv
CMS_BIND_ADDRESS=0.0.0.0
CMS_HTTP_PORT=9000
DJANGO_ALLOWED_HOSTS=服务器IP
DJANGO_CSRF_TRUSTED_ORIGINS=http://服务器IP:9000
```

修改后执行 `docker compose --env-file .env.docker up -d` 重新创建受影响容器，并放行服务器对应端口。通过本机反向代理访问时可保留 `CMS_BIND_ADDRESS=127.0.0.1`；仅安装 Docker 和 Compose 的服务器可按仓库根目录 [部署说明](../DEPLOY.md) 中的容器命令生成配置，无需在宿主机安装 Python。

公网部署应在前方配置 HTTPS 反向代理，将 `CMS_PUBLIC_SCHEME=https`、可信来源改为 HTTPS，并设置合适的 HSTS。该 scheme 是受控部署配置，Nginx 会覆盖外部传入的协议头。端口 8000 和数据库不映射到宿主机。AI 服务密钥可通过 `PIPECLOUD_AI_API_KEY` 配置；不需要外部模型时保持为空。

## 更新与维护

更新前备份 MySQL、私有文件卷和 `.env.docker`。然后拉取代码，停止应用写入并执行：

```sh
docker compose --env-file .env.docker stop frontend web tasks events
docker compose --env-file .env.docker build
docker compose --env-file .env.docker run --rm initialize
docker compose --env-file .env.docker up -d
python scripts/smoke_docker.py
```

初始化可重复执行；`init_admin` 会按 `.env.docker` 同步指定管理员密码，因此修改网站密码后也应更新部署配置。模型迁移以代码中的 migration 为准，不改写已有历史迁移。数据库结构升级后如需回滚，应同时评估数据库恢复，不能只回退镜像。

查看状态与日志：

```sh
docker compose --env-file .env.docker ps -a
docker compose --env-file .env.docker logs --tail=100 initialize web tasks events
docker compose --env-file .env.docker exec web python manage.py check
```

首次启动可能需要下载基础镜像和安装依赖。若 Docker Hub 连接超时，检查 Docker Desktop 和终端的代理配置；不要将代理凭据写进仓库。

依赖下载缓慢时，可通过 `docker compose build --build-arg DEBIAN_MIRROR=镜像站地址 --build-arg PIP_INDEX_URL=索引地址` 使用可信镜像站，命令中同样需要添加 `--env-file .env.docker`。Debian 镜像站需同时提供 `/debian` 和 `/debian-security`，默认使用官方 HTTPS 源。代理可通过 Docker 的标准 `HTTP_PROXY` / `HTTPS_PROXY` build 参数传入，项目不会将其设为运行时环境。

## 独立部署验证

CI 使用独立 Compose 项目和新卷验证首次初始化、重复初始化、健康检查、登录、插件契约、来源应用文件复用、后台计算和结果下载。手动使用 `scripts/smoke_docker.py --calculate` 会创建样例应用和文件，只应在临时测试环境使用。日常验证不传该参数。
