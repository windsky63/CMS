FROM node:22-bookworm-slim AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
COPY scripts/export_plugin_contracts.mjs /app/scripts/export_plugin_contracts.mjs
RUN npm run build

FROM python:3.13-slim-bookworm AS python-build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
ARG DEBIAN_MIRROR=https://deb.debian.org
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN sed -i "s|http://deb.debian.org|${DEBIAN_MIRROR}|g" /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o Acquire::https::Timeout=120 update \
    && apt-get install -y --no-install-recommends build-essential default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements-production.txt /requirements/
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /requirements/requirements-production.txt

FROM python:3.13-slim-bookworm AS backend
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 \
    DJANGO_SETTINGS_MODULE=backend.production PYTHONPATH=/app/backend
ARG DEBIAN_MIRROR=https://deb.debian.org
RUN sed -i "s|http://deb.debian.org|${DEBIAN_MIRROR}|g" /etc/apt/sources.list.d/debian.sources \
    && apt-get -o Acquire::Retries=3 -o Acquire::https::Timeout=120 update \
    && apt-get install -y --no-install-recommends libmariadb3 libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 cms \
    && useradd --uid 10001 --gid cms --create-home cms \
    && mkdir -p /var/lib/cms/private_media /var/lib/cms/state /var/lib/cms/static \
    && chown -R cms:cms /var/lib/cms
COPY --from=python-build /opt/venv /opt/venv
COPY --chown=cms:cms backend/ /app/backend/
COPY --chown=cms:cms docs/ /app/docs/
COPY --chown=cms:cms README.md /app/README.md
COPY --chown=cms:cms deploy/docker/ /app/deploy/docker/
COPY --from=frontend-build /app/frontend/dist/plugin-contracts.json /app/frontend/dist/plugin-contracts.json
WORKDIR /app/backend
USER cms
EXPOSE 8000
CMD ["gunicorn", "--config", "/app/deploy/docker/gunicorn.conf.py", "backend.wsgi:application"]

FROM nginxinc/nginx-unprivileged:1.28-alpine AS frontend
COPY --from=frontend-build /app/frontend/dist/ /usr/share/nginx/html/
COPY deploy/docker/nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 8080
