<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/header.webp" width="100%" alt="Atlas: Learn. Support. Grow. A titan holds up a glass globe with a chat typing indicator on a sky-blue background.">
</p>

<h1 align="center">Atlas</h1>

<p align="center">
  <strong>English</strong> · <a href="README.vi.md">Tiếng Việt</a>
</p>

<p align="center">
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/ci.yml?branch=main&style=flat-square&logo=githubactions&logoColor=white&label=CI" alt="CI"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/codeql.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/codeql.yml?branch=main&style=flat-square&logo=github&logoColor=white&label=CodeQL" alt="CodeQL"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/security.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/security.yml?branch=main&style=flat-square&logo=trivy&logoColor=white&label=Security" alt="Security"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/images.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/images.yml?branch=main&style=flat-square&logo=docker&logoColor=white&label=Images" alt="Images"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/infra.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/infra.yml?branch=main&style=flat-square&logo=terraform&logoColor=white&label=Infra" alt="Infra"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/releases"><img src="https://img.shields.io/github/v/release/ziu222/assistance-chatbot?display_name=tag&style=flat-square&logo=semanticrelease&logoColor=white&label=Release" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square&logo=opensourceinitiative&logoColor=white" alt="License: MIT"></a>
</p>

<p align="center">
  <strong>Multi-tenant AI customer-support &amp; order platform with a human in the loop.</strong><br/>
  Customers chat via an isolated Shadow DOM widget, standalone link (<code>/c/{key}</code>), Facebook Messenger, or Zalo OA; staff reply from a unified inbox; an AI agent earns autonomy step by step along a measured trust ladder.
</p>

---

## Trust Ladder: Manual → Shadow → Learning → Autopilot

Atlas never turns an LLM loose on customers on day one. Every tenant progresses through four explicit operating modes, and Autopilot is enabled **per intent** rather than all at once:

| Mode | Customer Experience | What the Agent Does | How Quality Is Measured |
|---|---|---|---|
| **Manual** | Staff answer everything directly | Stays out of the conversation | Baseline human response history |
| **Shadow** | Staff answer everything directly | Drafts replies blindly in the background without showing them to staff | Calibrated LLM Judge scores blind `(draft, human_reply)` pairs on the primary draft model |
| **Learning** | Staff send replies from the inbox | Surfaces drafts in the inbox for staff to use, edit, or discard | Staff edits and owner feedback feed versioned knowledge releases gated by behavioral evals |
| **Autopilot** | Bot auto-replies **only** on proven intents | Every candidate reply passes a single code-enforced 13-rule fail-closed send gate | Post-send monitoring (staff corrections, 24h adjacent customer reactions, owner labels, amount conflicts) auto-demotes failing intents back to Learning |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png" width="100%" alt="Atlas Trust Ladder and Per-Intent Autopilot Lifecycle diagram showing progression from Manual through Shadow, Learning, Readiness Gate, and Autopilot, plus Eval Gate, Auto-Demoted fallback, and Kill Switch.">
</picture>

> Interactive diagram: [docs/diagrams/trust-ladder.html](docs/diagrams/trust-ladder.html) · Spec: [docs/diagrams/trust-ladder.json](docs/diagrams/trust-ladder.json)

### Per-Intent Promotion & Continuous Safety
- **Readiness gate (first enable)**: An intent can only be promoted to Autopilot after collecting at least **30 blind Shadow pairs** on the current primary draft model, with a **calibrated judge**, `≥ 85%` sendable rate, `≤ 2%` wrong rate, and `0` critical amount/policy conflicts.
- **Knowledge release protection**: Every knowledge release runs a per-intent behavioral eval suite (checking grounding, no hallucinated numbers, and no unnecessary handoffs, with `entry_id` + `entry_hash` staleness guards on price/shipping assertions). Regressing Learning releases are blocked from publishing; manual owner edits still publish and auto-demote only the affected intents (`eval_regressed`).
- **Config & model drift protection**: Changing the template, template version, prompt version, or `classify`/`draft` route models immediately stops auto-sending (`config_changed`) until re-verified.
- **Order-flow learning**: Confirmed orders record which fields customers actually filled (`filled_fields`); the inbox suggests adding or dropping required order fields once enough samples exist, and an owner approval publishes a new versioned `OrderFlow` (`GET/POST /api/v1/order-flow/learning-suggestions`).

---

## System Architecture

Atlas is a **FastAPI modular monolith** backed by **PostgreSQL 17** and **Redis**, with clean Clean-Architecture module boundaries enforced automatically by AST unit tests (`backend/tests/unit/test_architecture.py`).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png" width="100%" alt="Atlas System Architecture diagram showing Customer Widget, Admin Inbox, FastAPI API + SSE, Redis Pub/Sub, Outbox Relay, PostgreSQL 17, Agent Worker, Shadow & Learning workers, and LLM Failover.">
</picture>

> Interactive diagram: [docs/diagrams/atlas-architecture.html](docs/diagrams/atlas-architecture.html) · Spec: [docs/diagrams/atlas-architecture.json](docs/diagrams/atlas-architecture.json)

### Core Architectural Guarantees
- **Exactly-once inbound ingestion & transactional outbox**: Inbound messages are stored once (unique index) with a gapless per-conversation `sequence` under a row lock, in the same PostgreSQL transaction as their outbox record — [ADR-0013](docs/adr/0013-idempotency-sequence-outbox.md).
- **Strict server-side tenant isolation**: Tenant identity is resolved exclusively on the server; foreign keys use composite `(tenant_id, id)` keys — [ADR-0014](docs/adr/0014-tenant-context-customer-identity.md).
- **Isolated iframe widget**: Customer chat runs inside a sandboxed iframe (`loader.js` → `/w/<public_key>`) with signed Bearer JWTs and a `frame-ancestors` origin allowlist — [ADR-0017](docs/adr/0017-widget-iframe-token-origin.md).
- **Signal-only realtime SSE**: Outbox relay polls PostgreSQL via `SKIP LOCKED` and fans out ID-only signals through Redis pub/sub to FastAPI SSE streams; REST remains the source of truth — [ADR-0018](docs/adr/0018-realtime-sse-signals.md).
- **DB-backed staff sessions**: Admin inbox authenticates with `__Host-sid` session cookies stored in PostgreSQL — [ADR-0029](docs/adr/0029-minimal-staff-auth.md).
- **Customer PII erasure**: One staff action (`POST /api/v1/customers/{id}/erase-pii`, CSRF-protected) anonymizes the customer, their channel identities and customer links, closes their conversations, redacts message content and handoff summaries, and clears customer fields on order requests in a single tenant-scoped transaction.
- **Stateless models, durable knowledge**: Business facts, policies, and product catalogs live in versioned PostgreSQL releases rather than model memory, with provider abstraction and automatic failover across Anthropic and OpenAI routes — [ADR-0015](docs/adr/0015-llm-provider-abstraction-and-failover.md), [ADR-0030](docs/adr/0030-stateless-model-durable-knowledge.md).

### Module Boundaries

The AST tests in `backend/tests/unit/test_architecture.py` fail the build if `agent_runtime` imports a send-side module or writes `messages`, if anything but `outbound` writes `messages` with raw SQL, if anything but `outbound/ai_reply.py` writes a bot message, or if a `domain/` layer imports I/O.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png" width="100%" alt="Atlas module boundaries: integration and inbox write customer and staff messages through conversation; only outbound writes bot and system messages; agent_runtime is fenced to draft-only agent_drafts; domain layers stay free of I/O.">
</picture>

> Light: [docs/diagrams/module-boundaries.html](docs/diagrams/module-boundaries.html) · Dark: [docs/diagrams/module-boundaries-dark.html](docs/diagrams/module-boundaries-dark.html)

### Unified Multi-Channel Flow

Every channel is a two-way adapter: inbound webhooks are verified, de-duplicated and normalized into one `NormalizedChannelEvent`, and replies leave through `outbound_deliveries` after the send gate checks each channel's `ChannelCapabilities` — [ADR-0036](docs/adr/0036-unified-multichannel-inbox.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png" width="100%" alt="Atlas multi-channel flow: Webchat, Messenger and Zalo OA pass verified channel adapters into ReceiveInboundMessage, PostgreSQL and the outbox relay to the unified inbox; DeliveryWorker sends replies back through each provider API.">
</picture>

> Light: [docs/diagrams/multichannel-flow.html](docs/diagrams/multichannel-flow.html) · Dark: [docs/diagrams/multichannel-flow-dark.html](docs/diagrams/multichannel-flow-dark.html)

---

## Message & Autopilot Send-Gate Pipeline

`AgentRunner` is strictly **draft-only**: it classifies intent, retrieves grounded knowledge/catalog entries, and persists a draft. It is architecturally forbidden from importing `outbound` or writing to `messages`. Only `AutopilotStage` can promote a draft to a sent bot reply — and only after all **13 fail-closed gate rules** pass.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png" width="100%" alt="Message and Autopilot Send-Gate Pipeline diagram showing Inbound Turn, PolicyStage, AgentRunner, 13-rule Send Gate, send_ai_reply with FOR UPDATE lock, Post-Send Check, Learning Inbox fallback, Staff Sends, and Auto-Demote.">
</picture>

> Interactive diagram: [docs/diagrams/autopilot-pipeline.html](docs/diagrams/autopilot-pipeline.html) · Spec: [docs/diagrams/autopilot-pipeline.json](docs/diagrams/autopilot-pipeline.json)

### Who Answers an Inbound Turn

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png" width="100%" alt="Atlas inbound turn decision tree: staff replies when a human is handling or the agent is off, a ticket opens when the customer asks for a person, Shadow mode yields a scored draft, and in Learning mode the bot replies only when the intent is on autopilot and the send gate passes.">
</picture>

> Light: [docs/diagrams/inbound-turn.html](docs/diagrams/inbound-turn.html) · Dark: [docs/diagrams/inbound-turn-dark.html](docs/diagrams/inbound-turn-dark.html)

### Ordered 13-Rule Fail-Closed Send Gate (`outbound/domain/gate.py`)

Every blocked draft falls back cleanly to the **Learning** inbox so staff still see the draft — zero lost turns.

| Priority | Rule | What It Blocks |
|---:|---|---|
| 1 | `kill_switch` | Tenant `ai_enabled = false` or `auto_send = false` |
| 2 | `intent_not_enabled` | Any intent of the turn is not in `autopilot`, or is in `NEVER_AUTOPILOT_INTENTS` / `handoff_intents` |
| 3 | `config_changed` | Run `config_key` (`template`, `template_version`, `prompt_version`, `models.classify`, `models.draft`) differs from enabled config keys |
| 4 | `model_not_primary` | Draft was produced by a fallback model instead of the route's primary draft model (falls back to Learning without demoting) |
| 5 | `not_grounded` | Draft is ungrounded (`grounded = false`) or fails deterministic `validate_draft` checks |
| 6 | `needs_human` | Draft explicitly requests human handoff |
| 7 | `order_flow` | Conversation has an active order request flow |
| 8 | `product_mismatch` | Customer named a specific product/SKU that the draft did not cite |
| 9 | `handling` | Conversation `handling != 'bot'` or conversation is closed |
| 10 | `stale` | A newer customer message or staff reply arrived after `based_on_sequence` (re-checked under `FOR UPDATE` lock) |
| 11 | `bot_streak` | 3 or more consecutive bot messages without a customer reply |
| 12 | `channel` | Channel provider is not in `AI_SEND_PROVIDERS` or fails channel window/quota checks |
| 13 | `catalog_stale` | Draft quotes amounts from an externally synced catalog item older than `catalog_max_age_hours` (CSV uploads never expire) |

### Post-Send Monitoring & Automatic Demotion
Once `send_ai_reply` commits the bot message (idempotent key `ai:<draft_id>`), Atlas monitors four live signals and automatically demotes the intent back to **Learning** when quality slips:
- **Staff correction** within 10 minutes of a bot reply.
- **Customer negative reaction** (adjacent customer message within 24 hours with negative signal).
- **Owner / staff bad-reply label** marked directly in the inbox.
- **Amount / price conflict** detected against current knowledge or catalog data.

---

## Order Flow & Learning Loop

When a customer wants to buy, the bot checks stock and price, fills a structured order request one missing field at a time, and hands a complete request to staff — it never claims an order is placed. Confirmed orders feed field suggestions (7-day window, ≥ 5 orders, ≥ 60% ratio) that the owner approves into a new versioned `OrderFlow` — [ADR-0035](docs/adr/0035-order-flow-and-order-requests.md), [design 03](docs/design/03-order-flow-and-unified-inbox.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png" width="100%" alt="Atlas order flow: order intent, stock check, order request filled one field at a time, staff ticket when ready, staff confirmation, then field suggestions approved by the owner into a new OrderFlow release.">
</picture>

> Light: [docs/diagrams/order-flow.html](docs/diagrams/order-flow.html) · Dark: [docs/diagrams/order-flow-dark.html](docs/diagrams/order-flow-dark.html)

---

## Repository Structure

| Directory | Contents |
|---|---|
| `backend/` | FastAPI modular monolith (Clean Architecture), Alembic migrations, background workers, unit & integration tests against real PostgreSQL (`909` tests), LLM eval harness |
| `widget/` | `loader.js` (`≈ 2.1 kB` gzip, `4 kB` release budget, `window.AtlasChat` API) + isolated React chat widget running inside the customer iframe (`/w/{key}`) or standalone page (`/c/{key}`) |
| `frontend/` | Admin inbox (React, TypeScript, TanStack Query, Feature-Sliced Design) + `vercel.json` |
| `e2e/` | Playwright end-to-end suite: widget ↔ inbox chat, standalone `/c/{key}` page, close/reopen conversations, customer links, SSE reconnect, XSS rendering, PII erasure, handoff, knowledge |
| `deploy/` | Infrastructure layer isolated from app code: `local/` (Compose + Observability), `free-stack/` ($0 Live Demo), `observability/` (Prometheus + Grafana), `aws/` (modular Terraform ECS/RDS/ElastiCache/OIDC) |
| `scripts/release/` | SemVer tag validation & deterministic release packager (`SHA256SUMS.txt` + loader size budget gate) |
| `docs/` | Design specs (`design/`), ADRs (`adr/`), embed recipes (`embed/`), eval reports (`evals/`), and operations runbooks (`ops/`, `runbooks/`) |

---

## Documentation Index

Start at the **[Documentation Hub](docs/README.md)** or jump directly to a layer:

| Layer | Hub / Entry Point | Highlights |
| --- | --- | --- |
| **Design Specs** | [docs/design/README.md](docs/design/README.md) | 6 step-by-step specs (`01` Webchat → `02` Agent → `03` Orders & Multi-Channel → `04` Shadow → `05` Learning → `06` Autopilot) |
| **Key ADRs** | [docs/adr/README.md](docs/adr/README.md) | 22 immutable ADRs (`ADR-0008` – `ADR-0039`) grouped into 5 architectural domains |
| **Modular Guides** | [docs/guides/README.md](docs/guides/README.md) | [01 Pipeline](docs/guides/01-test-pipeline.md) · [02 Local Dev](docs/guides/02-local-development.md) · [03 Channels](docs/guides/03-channel-integrations.md) · [04 Evals](docs/guides/04-running-evals.md) · [05 Deploy & Release](docs/guides/05-deployment-and-release.md) |
| **Evals & Datasets** | [docs/evals/README.md](docs/evals/README.md) | **545** `sim_shop` tasks (**23** categories, **12** shops across Beauty/Fashion/Home/Tech, **8** personas), **32** Judge golden pairs, **13** eval reports, Wilson 95% CI & McNemar test |
| **Embed Recipes** | [docs/embed/README.md](docs/embed/README.md) | WordPress, Haravan, Sapo, Shopify, Wix, Webflow, HTML/SPA |
| **Ops & Deployment** | [docs/ops/runbook.md](docs/ops/runbook.md) · [deploy/README.md](deploy/README.md) | [Zero-Cost Live Demo ($0/mo)](deploy/free-stack/README.md) · [AWS Terraform Blueprint](deploy/aws/README.md) · [Outbox Runbook](docs/runbooks/outbox.md) · [Security Policy](SECURITY.md) · [Changelog](CHANGELOG.md) |

---

## Running Locally

Requires **Docker**, **[uv](https://docs.astral.sh/uv/)**, and **Node LTS**.

```powershell
docker compose up -d postgres redis
cd backend
uv sync --extra dev
uv run alembic upgrade head
```

Create a sample tenant (a random password is printed **once**):

```powershell
uv run python -m app.entrypoints.cli seed --tenant "Shop A" --email owner@shop.test --origin http://localhost:5500
```

Start the processes, one per terminal. `WEBCHAT_TOKEN_SECRETS` is JSON of the form `{"k1": "<random string ≥ 32 bytes>"}` (see `backend/.env.example`):

```powershell
# 1. FastAPI API + SSE hub
cd backend; uv run uvicorn app.entrypoints.api:app --port 8000
```

```powershell
# 2. Outbox relay + background jobs
cd backend; uv run python -m app.entrypoints.worker
```

```powershell
# 3. Agent queue worker (drafts, shadow, autopilot)
cd backend; uv run python -m app.entrypoints.agent_worker
```

```powershell
# 4. Build customer widget
cd widget; npm ci; npm run build
```

```powershell
# 5. Admin inbox dev server
cd frontend; npm ci; npm run dev
```

```powershell
# 6. Demo host page for the widget
cd backend; uv run python -m http.server 5500 -d ../widget/demo
```

- **Sample host page**: `http://localhost:5500/?key=<public_key>` — click the chat button in the bottom-right corner.
- **Admin inbox**: `http://localhost:5173` — sign in with the email/password printed by the `seed` command.

---

## Testing

```powershell
# Backend lint + full unit & integration test suite (including architecture boundary tests)
cd backend; uv run ruff check .; uv run pytest
```

```powershell
# End-to-end Playwright tests (widget, standalone chat, inbox lifecycle, PII erasure)
cd e2e; npm ci; npx playwright test
```

E2E starts the API, worker, sample host page, and admin app automatically; it requires Postgres and Redis running and the widget already built. Locally it uses the installed Chrome.

---

## Security, Packaging, Release & Deployment

- **Supply-Chain & Static Security (GitHub Actions, all actions pinned to full commit SHAs):**
  - **CodeQL SAST** (`python`, `javascript-typescript`), **Trivy** (`fs`, `config`, container images → SARIF uploaded to GitHub Security tab), **Gitleaks** secret scanning, `pip-audit`, `npm audit`, and weekly **Dependabot** updates.
- **Container Packages (GHCR):**
  - Multi-stage non-root images (`ghcr.io/ziu222/assistance-chatbot-backend` with `UID 10001` & embedded widget; `ghcr.io/ziu222/assistance-chatbot-frontend` on `nginx-unprivileged:alpine-slim`) published with **SPDX SBOM** and **SLSA Build Provenance** attestations.
- **SemVer Release Pipeline:**
  - Automated **Release Drafter**, **Release Gate** (`loader.js <= 4 kB` gzip budget + checksum verification + clean-tree assertion), and tag-triggered **GitHub Releases** attaching `loader-vX.Y.Z.js`, `atlas-widget-vX.Y.Z.tar.gz`, version-pinned `compose.prod.yaml`, and `SHA256SUMS.txt`.
- **Deployment Topologies (`deploy/`):**
  - **Local Full-Stack & Observability:** `docker compose -f deploy/local/compose.prod.yaml -f deploy/local/compose.observability.yaml up --build -d` (includes Prometheus + Grafana pre-provisioned with `atlas-overview.json`).
  - **Zero-Cost Live Demo (`$0/mo`):** [deploy/free-stack/README.md](deploy/free-stack/README.md) (Vercel + Cloudflare + Render + Supabase PostgreSQL 17 + Upstash Redis).
  - **AWS Production IaC (CI-validated):** [deploy/aws/README.md](deploy/aws/README.md) — modular Terraform (`network`, `database`, `ecs`, `github-oidc`) validated with `terraform fmt/validate`, `tflint`, and `trivy config`.

---

## Operations

- **Health checks**: `/healthz` (process liveness), `/health/ready` (database readiness; reports Redis status without failing readiness when Redis is temporarily down).
- **Metrics**: API `/metrics` (`:8000`), worker `:9101/metrics`, agent-worker `:9102/metrics` (scraped by `deploy/observability/prometheus/prometheus.yml`).
- **Structured logging**: One-line JSON logs tagged with `trace_id`; never logs message content, tokens, or IPs.
- **Runbooks**: [docs/ops/runbook.md](docs/ops/runbook.md) · [docs/runbooks/outbox.md](docs/runbooks/outbox.md).
