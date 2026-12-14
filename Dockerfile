# syntax=docker/dockerfile:1.7
# Dos imágenes finales: "app" (seed, etl, servidor MCP) y "dbt".
# Corren como usuario sin privilegios y con dependencias instaladas desde uv.lock.

ARG PYTHON_IMAGE=python:3.13-slim-trixie@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.11.32@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE} AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

FROM base AS build-app
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

FROM base AS build-dbt
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --only-group dbt --no-install-project

FROM base AS app
COPY --from=build-app /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH
USER app
CMD ["erp-mcp"]

FROM base AS dbt
COPY --from=build-dbt /app/.venv /app/.venv
COPY dbt /app/dbt
ENV PATH=/app/.venv/bin:$PATH \
    HOME=/tmp \
    DO_NOT_TRACK=1 \
    DBT_PROFILES_DIR=/app/dbt \
    DBT_TARGET_PATH=/tmp/dbt-target \
    DBT_LOG_PATH=/tmp/dbt-logs
WORKDIR /app/dbt
USER app
CMD ["dbt", "build"]
