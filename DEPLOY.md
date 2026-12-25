# 服务器部署

此包用于 Docker Compose 部署，包含当前项目完整部署源码、数据库迁移和版本化初始化配置。前后端镜像由服务器构建；这是源码部署包，不是离线镜像包，首次启动需要联网拉取基础镜像和依赖。

服务器需要 Docker（Linux 容器）和 Docker Compose v2 或更新版本，无需在主机安装 Python、Node.js 或 MySQL。生产运行的 Python、Node 构建环境和 MySQL 都由镜像提供。

## 1. 解压

上传 `.tar.gz` 或 `.zip` 中任意一个即可，二者内容相同。例如：

```sh
tar -xzf cms-deploy-日期时间.tar.gz
cd CMS
```

包内 `RELEASE.json` 记录文件 SHA256、打包时间和插件版本。发布目录的 `SHA256SUMS.txt` 用于校验两个压缩包；可使用 `sha256sum -c SHA256SUMS.txt`。

## 2. 生成服务器配置

在解压后的 `CMS` 目录运行：

```sh
docker run --rm -v "${PWD}:/workspace" -w /workspace python:3.13-slim-bookworm python scripts/create_docker_env.py
```

该命令在服务器生成新的 `.env.docker`，不会打印密码，也不会覆盖已有配置。不要把开发机的 `.env` 或数据库复制进去。Linux 主机可执行 `chmod 600 .env.docker` 限制配置文件的读取权限。

使用管理员编辑器打开 `.env.docker`，根据服务器地址修改：

```dotenv
CMS_BIND_ADDRESS=0.0.0.0
CMS_HTTP_PORT=8080
DJANGO_ALLOWED_HOSTS=服务器IP,服务器域名
DJANGO_CSRF_TRUSTED_ORIGINS=http://服务器IP:8080,http://服务器域名:8080
```

只保留实际使用的 IP/域名，替换示意文字。服务器若有现成 HTTPS 反向代理，可保持 `CMS_BIND_ADDRESS=127.0.0.1`，将上游指向 `127.0.0.1:8080`，设置 `CMS_PUBLIC_SCHEME=https`，并把 `DJANGO_CSRF_TRUSTED_ORIGINS` 改为实际 HTTPS 地址。

保留自动生成的 `DJANGO_SECRET_KEY`、MySQL 密码及管理员密码。初始管理员用户名为 `ERP_ADMIN_USERNAME`，密码为 `ERP_ADMIN_PASSWORD`；它们只在服务器 `.env.docker` 中保存。AI 配置可选，不使用时保留为空。

## 3. 构建并启动

```sh
docker compose --env-file .env.docker config --quiet
docker compose --env-file .env.docker up -d --build --wait --wait-timeout 600
docker compose --env-file .env.docker ps -a
```

初始化容器会依次执行迁移、初始化配置、管理员创建和静态文件收集。`initialize` 正常结束显示 `Exited (0)`；数据库、Web、任务进程、事件进程和前端应持续运行。

访问 `http://服务器IP:8080` 或已配置的 HTTPS 域名。直接外部访问 8080 时需放行服务器相应端口；MySQL 和后端 8000 不需要对外开放。

## 4. 检查

```sh
docker compose --env-file .env.docker exec -T frontend wget -q -O- http://127.0.0.1:8080/health/
docker compose --env-file .env.docker exec -T web python manage.py check
docker compose --env-file .env.docker logs --tail=100 initialize web tasks events frontend
```

健康接口应返回 `{"status":"ok"}`。若初始化失败，先检查 `initialize` 的日志和配置，修复后重新执行启动命令。

## 数据与更新

本包不包含开发数据库、上传文件、密钥、插件本机状态、日志、虚拟环境、`node_modules` 或本机前端构建缓存。部署后使用服务器自己的数据库和命名卷，已有开发业务数据不会自动迁移。

若服务器已有部署，先备份数据库、私有文件、插件状态和 `.env.docker`，保留原 Compose 项目名及命名卷，按 [更新与维护](docs/docker.md) 操作。不要在生产环境运行 `docker compose down -v`，该命令会删除数据卷。

已有服务器更新时，不要重新生成 `.env.docker`。将新包解压到原部署目录，或将原 `.env.docker` 复制到新的 `CMS` 目录，确认 `COMPOSE_PROJECT_NAME` 与原部署一致。依次执行以下命令，每一步成功后再继续；初始化失败时先修复错误，不要启动新版应用：

```sh
docker compose --env-file .env.docker config --quiet
docker compose --env-file .env.docker build
docker compose --env-file .env.docker stop frontend web tasks events
docker compose --env-file .env.docker run --rm initialize
docker compose --env-file .env.docker up -d --wait --wait-timeout 600
docker compose --env-file .env.docker ps -a
docker compose --env-file .env.docker exec -T frontend wget -q -O- http://127.0.0.1:8080/health/
docker compose --env-file .env.docker exec -T web python manage.py check
```

迁移及初始化会随初始化容器执行，不需要复制开发数据库。更新会重新创建 Web、任务和事件容器，使其加载同一版本代码。更新后查看日志：`docker compose --env-file .env.docker logs --tail=100 initialize web tasks events frontend`。

维护者可从已提交的版本生成同样结构的部署包：`python scripts/package_release.py --ref HEAD`。压缩包只读取指定 Git 提交，包含该提交的源码和迁移，包内 `RELEASE.json` 可追溯对应提交；未提交修改与本机文件不会混入。

本包已进行前端生产构建、Django 检查、迁移一致性、插件边界、Compose 配置和压缩包完整性核对。打包机器未启动 Docker 引擎，未进行此次发布的镜像构建及容器启动验收；请在目标服务器完成上述启动与健康检查。
