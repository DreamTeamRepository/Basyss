FROM node:26-slim AS frontend-build

RUN npm install -g pnpm@10.28.1

WORKDIR /app

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml /app/
COPY frontend/package.json /app/frontend/
COPY packages/react-email/package.json /app/packages/react-email/

RUN pnpm install --frozen-lockfile --filter frontend...

COPY ./frontend /app/frontend

WORKDIR /app/frontend

ARG VITE_API_URL=

RUN pnpm build


FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1

# Un worker por defecto: en el droplet compartido con Charyss cada worker ocupa ~130 MB (ver deployment.md)
ENV WEB_CONCURRENCY=1

# Install uv
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#installing-uv
COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /uvx /bin/

# Compile bytecode
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#compiling-bytecode
ENV UV_COMPILE_BYTECODE=1

# uv Cache
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#caching
ENV UV_LINK_MODE=copy

WORKDIR /app/

# Place executables in the environment at the front of the path
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#using-the-environment
ENV PATH="/app/.venv/bin:$PATH"

# Producción sin el grupo dev (mypy, ruff, ty, pytest...: ~150 MB). El compose de desarrollo
# pasa DEV_DEPS=true porque scripts/test.sh corre los tests dentro del contenedor.
ARG DEV_DEPS=false

# Install dependencies
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#intermediate-layers
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-workspace --package app $([ "$DEV_DEPS" = true ] || echo --no-dev)

COPY ./backend/scripts /app/backend/scripts

COPY ./backend/pyproject.toml ./backend/alembic.ini /app/backend/

COPY ./backend/app /app/backend/app

COPY --from=frontend-build /app/backend/app/frontend /app/backend/app/frontend

# Sync the project
# Ref: https://docs.astral.sh/uv/guides/integration/docker/#intermediate-layers
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --package app $([ "$DEV_DEPS" = true ] || echo --no-dev)

WORKDIR /app/backend/

# Sin --workers: uvicorn toma WEB_CONCURRENCY y FORWARDED_ALLOW_IPS del entorno
CMD ["fastapi", "run"]
