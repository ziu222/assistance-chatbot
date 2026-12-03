# syntax=docker/dockerfile:1.7

# Stage 1: Build embeddable widget bundle (loader.js, app.js, app.css)
FROM node:22-slim AS widget-builder
WORKDIR /src/widget
COPY widget/package.json widget/package-lock.json ./
RUN npm ci
COPY widget/ ./
RUN npm run build

# Stage 2: Install locked Python production dependencies with uv
FROM python:3.12-slim AS python-builder
COPY --from=ghcr.io/astral-sh/uv:0.6.14 /uv /uvx /bin/
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src ./src
COPY backend/migrations ./migrations
COPY backend/alembic.ini ./alembic.ini
RUN uv sync --frozen --no-dev

# Stage 3: Minimal non-root runtime image (shared by API, relay/delivery worker, and agent worker)
FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.source="https://github.com/ziu222/assistance-chatbot" \
      org.opencontainers.image.description="Atlas multi-tenant AI customer support backend and workers" \
      org.opencontainers.image.licenses="MIT"

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 atlas \
    && useradd --uid 10001 --gid 10001 --home-dir /app --shell /usr/sbin/nologin atlas

WORKDIR /app
COPY --from=python-builder --chown=atlas:atlas /app/.venv /app/.venv
COPY --from=python-builder --chown=atlas:atlas /app/src /app/src
COPY --from=python-builder --chown=atlas:atlas /app/migrations /app/migrations
COPY --from=python-builder --chown=atlas:atlas /app/alembic.ini /app/alembic.ini
COPY --from=widget-builder --chown=atlas:atlas /src/widget/dist /app/widget/dist

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    WIDGET_DIST_DIR="/app/widget/dist"

USER atlas
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]

CMD ["uvicorn", "app.entrypoints.api:app", "--host", "0.0.0.0", "--port", "8000"]
