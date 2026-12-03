# Zero-Cost Live Demo Stack ($0 / month)

Deploy a live, clickable Atlas demo for recruiters and evaluators without paying for cloud hosting:

| Layer | Provider (Free Tier) | Role |
| --- | --- | --- |
| **Admin SPA** | **Vercel** (`frontend/vercel.json`) | Hosts React + TypeScript Admin Inbox with automatic PR previews. |
| **Backend + Widget** | **Render** (`deploy/free-stack/render.yaml`) | Pulls `ghcr.io/ziu222/assistance-chatbot-backend:latest`, runs `alembic upgrade head`, serves `/api/*`, `/w/{key}`, `/c/{key}`, and `/widget/loader.js`. |
| **Database** | **Supabase PostgreSQL 17** | Managed Postgres with `pgvector` extension enabled. |
| **Cache & Rate Limit** | **Upstash Redis** | Managed serverless Redis TLS (`rediss://...`) for rate limiting and SSE pub/sub. |
| **Edge & CDN** | **Cloudflare** | DNS, Full (Strict) TLS, WAF, and edge caching for `/widget/*`. |

## 10-Minute Setup

1. **Supabase:** Create a free project in Singapore (`ap-southeast-1`), enable the `vector` extension (`CREATE EXTENSION IF NOT EXISTS vector;`), and copy the direct PostgreSQL connection string (`postgresql+asyncpg://...`).
2. **Upstash:** Create a free Redis database in Singapore and copy the `rediss://...` URI.
3. **Render:** Import this repository using `deploy/free-stack/render.yaml`, then fill the environment variables in the Render dashboard (`DATABASE_URL`, `REDIS_URL`, `PUBLIC_ORIGIN`, `STAFF_ORIGIN`, `WEBCHAT_TOKEN_SECRETS`, and optional `CHANNEL_CREDENTIALS_KEY` / LLM key).
4. **Vercel:** Import `frontend/` as root directory (`frontend/vercel.json` is detected automatically). Add a Vercel rewrite or Cloudflare route so `/api/*` proxies to your Render origin.
5. **Seed a Demo Shop:** Run `python -m app.entrypoints.cli seed` once against your Supabase DB, then copy the standalone chat link `/c/{public_key}` from **Channels** to share a 1-click live chat demo.
