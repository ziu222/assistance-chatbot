# 02 — Local Development & Testing

## Prerequisites

- **Docker Desktop** (PostgreSQL 17 `pgvector` + Redis 7)
- **[uv](https://docs.astral.sh/uv/)** (Python 3.12)
- **Node.js 22 LTS**

## 1. Bootstrap Infrastructure & Schema

```bash
docker compose up -d postgres redis
cd backend
uv sync --extra dev
uv run alembic upgrade head
```

## 2. Seed a Demo Shop

```bash
cd backend
uv run python -m app.entrypoints.cli seed \
  --tenant "Demo Shop" \
  --email owner@shop.test \
  --origin http://localhost:5500
```

Save the generated `password` and `public_key` printed once by the CLI.

## 3. Run Application Processes

Atlas runs **3 backend entrypoints** from the same codebase (see `Makefile` for shortcuts):

```bash
# Terminal 1 — FastAPI REST + SSE Hub (port 8000)
cd backend && uv run uvicorn app.entrypoints.api:app --port 8000

# Terminal 2 — Outbox Relay + Delivery Worker (single leader, metrics on :9101)
cd backend && uv run python -m app.entrypoints.worker

# Terminal 3 — Agent Queue Worker (optional for AI drafts/shadow/autopilot, metrics on :9102)
cd backend && uv run python -m app.entrypoints.agent_worker

# Terminal 4 — Build widget bundle
cd widget && npm ci && npm run build

# Terminal 5 — Admin Inbox SPA (port 5173, proxies /api -> :8000)
cd frontend && npm ci && npm run dev
```

## 4. Verification Commands

```bash
# Backend lint, formatting, architecture boundaries, and full pytest suite (884+ tests)
cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest -q

# Frontend typecheck, Vitest unit tests, and production build
cd frontend && npm run typecheck && npm test && npm run build

# Widget unit tests and bundle size check (loader.js <= 4 kB gzip)
cd widget && npm test && npm run build

# Full Playwright E2E suite (widget <-> inbox)
cd e2e && npm ci && npx playwright test
```
