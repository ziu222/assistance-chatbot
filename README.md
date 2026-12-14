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
  Isolated Shadow DOM widget, standalone <code>/c/{key}</code> page, Facebook Messenger &amp; Zalo OA — unified in one inbox where AI earns autonomy step by step.
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Built for Safety</strong>
      <ul>
        <li><strong>Draft-only runtime:</strong> <code>agent_runtime</code> is fenced by AST tests and cannot import <code>outbound</code> or write <code>messages</code>.</li>
        <li><strong>Fail-closed Send Gate:</strong> every auto-reply passes deterministic rules before leaving; blocked drafts fall back to Learning.</li>
        <li><strong>Zero currency hallucination:</strong> minor-unit ISO-4217 validation + <code>convert_currency="false"</code>.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Built for Operations</strong>
      <ul>
        <li><strong>4-step Trust Ladder:</strong> Manual → Shadow → Learning → Per-Intent Autopilot.</li>
        <li><strong>Multilingual out of the box:</strong> declarative <code>LocalePack</code> (<code>vi</code>, <code>en</code>, <code>ja</code>) preserving 100% Prompt Cache.</li>
        <li><strong>Cloud-agnostic deploy:</strong> Docker Compose + Prometheus/Grafana, $0 live demo, or AWS Terraform.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Trust Ladder: Manual → Shadow → Learning → Autopilot

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png" width="100%" alt="Atlas Trust Ladder and Per-Intent Autopilot Lifecycle diagram showing progression from Manual through Shadow, Learning, Readiness Gate, and Autopilot, plus Eval Gate, Auto-Demoted fallback, and Kill Switch.">
</picture>

> Interactive diagram: [docs/diagrams/trust-ladder.html](docs/diagrams/trust-ladder.html) · Spec: [docs/diagrams/trust-ladder.json](docs/diagrams/trust-ladder.json)

| Mode | Customer Experience | Agent Role | Quality Gate |
|---|---|---|---|
| **Manual** | Staff answer directly | Inactive | Human response baseline |
| **Shadow** | Staff answer directly | Blind background drafts | Calibrated LLM Judge pairs `(draft, human_reply)` |
| **Learning** | Staff reply from inbox | Drafts shown to use, edit, or discard | Staff edits feed versioned knowledge releases via eval gate |
| **Autopilot** | Bot auto-replies **only** on proven intents | Passes fail-closed Send Gate | Post-send monitoring auto-demotes failing intents to Learning |

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Per-Intent Readiness &amp; Drift Protection</strong>
      <ul>
        <li><strong>Readiness gate:</strong> ≥ 30 blind Shadow pairs on primary draft model, calibrated judge, ≥ 85% sendable, ≤ 2% wrong, 0 critical amount/policy conflicts.</li>
        <li><strong>Config drift guard:</strong> template, prompt, or model changes trigger <code>config_changed</code> until re-verified.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Release &amp; Order-Flow Learning</strong>
      <ul>
        <li><strong>Knowledge eval gate:</strong> blocks regressing Learning releases; owner edits auto-demote only affected intents (<code>eval_regressed</code>).</li>
        <li><strong>Order-flow suggestions:</strong> confirmed <code>filled_fields</code> feed owner-approved <code>OrderFlow</code> releases.</li>
      </ul>
    </td>
  </tr>
</table>

---

## System Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png" width="100%" alt="Atlas System Architecture diagram showing Customer Widget, Admin Inbox, FastAPI API + SSE, Redis Pub/Sub, Outbox Relay, PostgreSQL 17, Agent Worker, Shadow & Learning workers, and LLM Failover.">
</picture>

> Interactive diagram: [docs/diagrams/atlas-architecture.html](docs/diagrams/atlas-architecture.html) · Spec: [docs/diagrams/atlas-architecture.json](docs/diagrams/atlas-architecture.json)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Data &amp; Isolation Guarantees</strong>
      <ul>
        <li><strong>Exactly-once ingestion &amp; outbox:</strong> unique index + gapless per-conversation <code>sequence</code> under row lock (<a href="docs/adr/0013-idempotency-sequence-outbox.md">ADR-0013</a>).</li>
        <li><strong>Strict tenant isolation:</strong> server-resolved tenant context &amp; composite <code>(tenant_id, id)</code> keys (<a href="docs/adr/0014-tenant-context-customer-identity.md">ADR-0014</a>).</li>
        <li><strong>Customer PII erasure:</strong> single CSRF-protected transaction anonymizes profile, channel identities, links, messages, and orders.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Channels, Realtime &amp; LLM Failover</strong>
      <ul>
        <li><strong>Isolated widget:</strong> Shadow DOM <code>loader.js</code> (≈ 2.3 kB gzip), Bearer JWTs, dynamic <code>frame-ancestors</code>, standalone <code>/c/{key}</code> (<a href="docs/adr/0017-widget-iframe-token-origin.md">ADR-0017</a>).</li>
        <li><strong>Signal-only SSE:</strong> Outbox relay (<code>SKIP LOCKED</code>) → Redis pub/sub → SSE streams (<a href="docs/adr/0018-realtime-sse-signals.md">ADR-0018</a>).</li>
        <li><strong>Stateless models:</strong> durable PostgreSQL knowledge + Anthropic/OpenAI failover (<a href="docs/adr/0015-llm-provider-abstraction-and-failover.md">ADR-0015</a>, <a href="docs/adr/0030-stateless-model-durable-knowledge.md">ADR-0030</a>).</li>
      </ul>
    </td>
  </tr>
</table>

<details>
<summary><strong>Explore Module Boundaries &amp; Unified Multi-Channel Flow Diagrams</strong></summary>

<br/>

AST tests in `backend/tests/unit/test_architecture.py` enforce Clean Architecture boundaries (only `outbound` writes bot/system `messages`; `domain/` stays free of I/O).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png" width="100%" alt="Atlas module boundaries diagram">
</picture>

> Light: [docs/diagrams/module-boundaries.html](docs/diagrams/module-boundaries.html) · Dark: [docs/diagrams/module-boundaries-dark.html](docs/diagrams/module-boundaries-dark.html)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png" width="100%" alt="Atlas multi-channel flow diagram">
</picture>

> Light: [docs/diagrams/multichannel-flow.html](docs/diagrams/multichannel-flow.html) · Dark: [docs/diagrams/multichannel-flow-dark.html](docs/diagrams/multichannel-flow-dark.html)

</details>

---

## Message & Autopilot Send-Gate Pipeline

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png" width="100%" alt="Message and Autopilot Send-Gate Pipeline diagram showing Inbound Turn, PolicyStage, AgentRunner, 13-rule Send Gate, send_ai_reply with FOR UPDATE lock, Post-Send Check, Learning Inbox fallback, Staff Sends, and Auto-Demote.">
</picture>

> Interactive diagram: [docs/diagrams/autopilot-pipeline.html](docs/diagrams/autopilot-pipeline.html) · Spec: [docs/diagrams/autopilot-pipeline.json](docs/diagrams/autopilot-pipeline.json)

<table>
  <tr>
    <td width="55%" valign="top">
      <strong>Ordered Fail-Closed Send Gate (<code>outbound/domain/gate.py</code>)</strong>
      <ol>
        <li><code>kill_switch</code> — tenant <code>ai_enabled</code> or <code>auto_send</code> is off</li>
        <li><code>intent_not_enabled</code> — intent blocked or not in <code>autopilot</code></li>
        <li><code>locale_pack_missing</code> / <code>locale_not_enabled</code> — unverified language</li>
        <li><code>config_changed</code> — template, prompt, or route model drifted</li>
        <li><code>model_not_primary</code> — fallback model draft (falls back to Learning)</li>
        <li><code>not_grounded</code> — ungrounded or fails deterministic <code>validate_draft</code></li>
        <li><code>needs_human</code> — draft requests human handoff</li>
        <li><code>order_flow</code> — active order collection flow</li>
        <li><code>product_mismatch</code> — customer named a SKU not cited by draft</li>
        <li><code>handling</code> — conversation not in <code>bot</code> / <code>open</code></li>
        <li><code>stale</code> — newer message arrived (re-checked under <code>FOR UPDATE</code>)</li>
        <li><code>bot_streak</code> — ≥ 3 consecutive bot messages</li>
        <li><code>channel</code> / <code>catalog_stale</code> — window, quota, or stale sync</li>
      </ol>
    </td>
    <td width="45%" valign="top">
      <strong>Post-Send Auto-Demotion Signals</strong>
      <ul>
        <li>Staff correction within 10 minutes of bot reply</li>
        <li>Negative customer reaction within 24 hours</li>
        <li>Owner / staff bad-reply label in inbox</li>
        <li>Currency-aware amount conflict vs catalog/knowledge</li>
      </ul>
      <details>
        <summary><strong>Inbound Turn Decision Tree</strong></summary>
        <br/>
        <picture>
          <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-dark.png">
          <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png">
          <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png" width="100%" alt="Atlas inbound turn decision tree">
        </picture>
      </details>
    </td>
  </tr>
</table>

---

## Multilingual, Multi-Currency & Fault-Tolerant AI

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-multilingual.webp" width="100%" alt="Atlas Multilingual & Multi-Currency architecture banner showing Vi, En, Ja locale packs, currency validation, and prompt cache preservation.">
</p>

> Design spec: [07 — Multilingual & Globalization](docs/design/07-multilingual-and-globalization.md) · Decision: [ADR-0040](docs/adr/0040-multilingual-locale-packs-and-currency.md)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Declarative <code>LocalePack</code> &amp; ISO-4217</strong>
      <ul>
        <li><strong>Zero core branching:</strong> rules, handoff phrases, <code>order_claim_patterns</code>, and order field labels live in immutable TOML packs (<code>vi</code>, <code>en</code>, <code>ja</code>).</li>
        <li><strong>Hysteretic detector:</strong> multi-script detection (<code>&lt; 0.5 ms</code>) resists flicker on short turns (<code>"OK"</code>, <code>"XL"</code>, SKUs) and respects <code>staff_override</code>.</li>
        <li><strong>Minor-unit currencies &amp; E.164:</strong> exact integer parsing for <code>VND</code>, <code>USD</code>, <code>EUR</code>, <code>JPY</code>, <code>THB</code>, <code>SGD</code> and international phone extraction.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Prompt Cache &amp; Graceful Degradation</strong>
      <ul>
        <li><strong>100% prefix cache intact:</strong> <code>SAFETY + DRAFT + &lt;knowledge&gt;</code> stays fixed; <code>&lt;reply_policy convert_currency="false"&gt;</code> appends at the dynamic tail.</li>
        <li><strong>Cross-lingual catalog search:</strong> <code>search_products(query, catalog_query)</code> unions native + translated <code>pg_trgm</code> queries.</li>
        <li><strong>Widget &amp; Inbox i18n:</strong> <code>data-lang</code>, <code>AtlasChat.setLocale()</code> (lazy <code>ja</code>), typed <code>frontend/src/shared/i18n/</code>, and per-conversation override.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Order Flow & AI Evaluation

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png" width="100%" alt="Atlas order flow: order intent, stock check, order request filled one field at a time, staff ticket when ready, staff confirmation, then field suggestions approved by the owner into a new OrderFlow release.">
</picture>

> Light: [docs/diagrams/order-flow.html](docs/diagrams/order-flow.html) · Dark: [docs/diagrams/order-flow-dark.html](docs/diagrams/order-flow-dark.html) · Evals Hub: [docs/evals/README.md](docs/evals/README.md)

| Dataset (`backend/evals/`) | Scale | Coverage |
|---|---|---|
| **Sim-Shop Benchmark** (`sim_shop/tasks.json`) | **545+ tasks** · **23 categories** | Grounding, price anti-hallucination, policy, prompt injection, informal Vietnamese, multi-intent, order edge cases, multilingual `en`/`ja` support |
| **Multi-Industry Shops** (`sim_shop/shops/`) | **12 shops** · **4 verticals** | Beauty, Fashion, Home, Tech (`catalog.csv`, `faq.json`, `policy.md`, `orders.json`) |
| **Judge & Authoring Suites** | **32 golden pairs** + **20 cases** | Shadow Judge calibration + Brand Voice & 3-line Handoff Summary evals |
| **4-Pillar Pipeline Eval** (`pipeline/`) | **Data · Quality · Ops · Cost** | Bitext adapter, offline & live LLM SLA gates, token/cost telemetry ([Pipeline Report](docs/reports/2026-12-09-pipeline-optimization-report.md)) |
| **CI Regression Gate** (`baseline.json`) | Every PR (`--fake`) | Wilson 95% CI, paired McNemar (`compare_runs.py`), token/cost & p95 latency budgets |

---

## Operate-Mode UI & ERP Business Logic Layer (BLL)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Admin Inbox SPA &amp; Customer Widget</strong>
      <ul>
        <li><strong>Operate-mode design system:</strong> Tailwind CSS v4, <code>lucide-react</code>, <code>sonner</code> toasts, Light &amp; Dark themes, <code>tabular-nums</code>, and WCAG-compliant contrast.</li>
        <li><strong>3-column Inbox workspace:</strong> grouped navigation, live conversation search, collapsible Right Inspector (channel/handler overview, quick actions, orders, linked customers, PII erasure), and 3-step Quick-Start Onboarding.</li>
        <li><strong>Zero-bloat Customer Widget:</strong> Light/Dark iframe CSS synced with Emerald Ink palette while keeping <code>loader.js</code> at <strong>2.28 kB gzip</strong> (<code>&lt;= 4 kB</code> ADR-0017 budget).</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>ERP-Grade Business Logic Layer (BLL)</strong>
      <ul>
        <li><strong>Backend Shared BLL (<code>shared/application/bll.py</code>):</strong> <code>ActorContext</code>, CQS <code>CommandHandler</code>/<code>QueryHandler</code> contracts, <code>BusinessRuleViolation</code> auto-mapped to standard HTTP errors.</li>
        <li><strong>Domain Value Objects &amp; RBAC:</strong> <code>Decimal</code>-exact <code>MicroUsdBudget</code> + 19-capability RBAC matrix (<code>staff &lt; admin &lt; owner</code>) mirrored across Backend &amp; Frontend.</li>
        <li><strong>Frontend Domain Core (<code>shared/domain/</code>):</strong> centralized <code>money.ts</code>, <code>permissions.ts</code>, and unified <code>formatBusinessError()</code> catalog.</li>
      </ul>
    </td>
  </tr>
</table>

| ERP BLL Phase | Scope | Status |
|---|---|---|
| **B1 · Shared BLL Core** | `MicroUsdBudget`, 19-capability RBAC matrix, `ActorContext`, CQS protocols, Frontend `shared/domain/` | **Shipped** |
| **B2 · Readiness &amp; Quick-Setup** | `GET /workspace/readiness`, `BotSilenceReasonResolver`, 1-click safe onboarding command | **Shipped** |
| **B3 · Service Desk Workbench** | Unified Inbox/Queue/Order filters, conversation AI diagnostics, atomic auto-claim on reply | **Shipped** |
| **B4 · Conversational OMS Lite** | Atomic order confirmation with `OrderFlowConfig` guard, price/currency snapshot, `redirected_external`, audit trail (`0035`) | **Shipped** |
| **B5 · Knowledge MDM &amp; Policy** | `SourceOwnershipRule` MDM, Shopee/TikTok Sandbox→Live catalog sync (`TokenRefreshCoordinator`), 6-topic onboarding &amp; schedule presets (`0036`) | **Shipped** |
| **B6 · AI Trust Center** | 4-level Trust Ladder UX, FinOps budget meter, `ChannelAutopilotCap`, allowlisted link/24h dedup guards, Expert drawer &amp; ADR-0041 (`0037`) | **Shipped** |
| **B7 · Marketplace &amp; Aggregator Chat** | Raw-body HMAC webhooks &amp; senders for Shopee Direct, TikTok Shop Direct, and Pancake Bridge behind `NormalizedChannelEvent` (`0038`) | **Shipped** |

---

## Repository Structure & Documentation

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-workspace.webp" width="100%" alt="Atlas monorepo workspace banner showing backend, widget, frontend, e2e, deploy, and docs modules.">
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Workspace Modules</strong>
      <table>
        <tr><td><code>backend/</code></td><td>FastAPI modular monolith, ERP BLL core, Alembic, workers, unit/Postgres tests, eval harness</td></tr>
        <tr><td><code>widget/</code></td><td>Shadow DOM <code>loader.js</code> (2.28 kB gzip) + Light/Dark React iframe (<code>/w/{key}</code>, <code>/c/{key}</code>)</td></tr>
        <tr><td><code>frontend/</code></td><td>Admin Inbox SPA (React, TS, Tailwind v4, TanStack Query, FSD + <code>shared/domain/</code>) + <code>vercel.json</code></td></tr>
        <tr><td><code>e2e/</code></td><td>Playwright E2E (chat, standalone, customer links, PII erasure, XSS, SSE)</td></tr>
        <tr><td><code>deploy/</code></td><td>Docker Compose + Observability, $0 Live Demo, AWS Terraform</td></tr>
        <tr><td><code>scripts/</code></td><td><code>bump_version.py</code>, <code>validate_tag.py</code>, deterministic release packager</td></tr>
      </table>
    </td>
    <td width="50%" valign="top">
      <strong>Documentation Index (<a href="docs/README.md">docs/README.md</a>)</strong>
      <table>
        <tr><td><strong>Design Specs</strong></td><td><a href="docs/design/README.md">Steps 1–6 (01 → 07)</a></td></tr>
        <tr><td><strong>ADRs</strong></td><td><a href="docs/adr/README.md">23 ADRs (ADR-0008 – ADR-0040)</a></td></tr>
        <tr><td><strong>Guides</strong></td><td><a href="docs/guides/01-test-pipeline.md">Pipeline</a> · <a href="docs/guides/02-local-development.md">Local Dev</a> · <a href="docs/guides/03-channel-integrations.md">Channels</a> · <a href="docs/guides/04-running-evals.md">Evals</a> · <a href="docs/guides/05-deployment-and-release.md">Release</a></td></tr>
        <tr><td><strong>Embed Recipes</strong></td><td><a href="docs/embed/README.md">WordPress, Shopify, Haravan, Sapo, Wix, Webflow, SPA</a></td></tr>
        <tr><td><strong>Ops &amp; Reports</strong></td><td><a href="docs/ops/runbook.md">Runbook</a> · <a href="docs/runbooks/outbox.md">Outbox</a> · <a href="docs/reports/2026-12-09-pipeline-optimization-report.md">Pipeline Report</a> · <a href="docs/reports/2026-12-09-step6-multilingual-audit.md">Step 6 Audit</a> · <a href="CHANGELOG.md">Changelog</a></td></tr>
      </table>
    </td>
  </tr>
</table>

---

## Security, Packaging & Deployment

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-security-deploy.webp" width="100%" alt="Atlas Security, Packaging, and Cloud Deployment banner showing supply-chain shield, container images, and infrastructure.">
</p>

| Pillar | Implementation |
|---|---|
| **Supply-Chain Security** | All GitHub Actions pinned to full commit SHAs · **CodeQL** (Python & TS) · **Trivy** (`fs`, `config`, container SARIF) · **Gitleaks** · `pip-audit` & `npm audit` · Dependabot |
| **GHCR & SemVer Releases** | Non-root multi-stage images (`backend` `UID 10001`, `frontend` `nginx-unprivileged`) with **SPDX SBOM** & **SLSA Provenance** · `bump_version.py` + `SHA256SUMS.txt` + `loader.js <= 4 kB` gate |
| **Deployment Topologies** | **Local + Observability:** `deploy/local/` (Prometheus + Grafana) · **Zero-Cost Demo (`$0/mo`):** [deploy/free-stack](deploy/free-stack/README.md) · **AWS Production IaC:** [deploy/aws](deploy/aws/README.md) (Terraform + OIDC + `tflint`) |

---

## Quickstart & Testing

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-quickstart.webp" width="100%" alt="Atlas Quickstart and Testing banner showing terminal launching API, worker, widget, and test suite.">
</p>

Requires **Docker**, **[uv](https://docs.astral.sh/uv/)**, and **Node LTS**:

```bash
make dev-infra          # Start PostgreSQL 17 (pgvector) + Redis
make lint               # Ruff + TypeScript typecheck + Widget build
make test               # Backend + Frontend + Widget test suites
make prod-up            # Full production-like Docker stack + Observability
```

<details>
<summary><strong>Step-by-step Local Setup, Seed &amp; Playwright E2E Commands</strong></summary>

```powershell
# 1. Start infrastructure & migrate
docker compose up -d postgres redis
cd backend; uv sync --extra dev; uv run alembic upgrade head

# 2. Seed sample tenant (prints one-time password)
uv run python -m app.entrypoints.cli seed --tenant "Shop A" --email owner@shop.test --origin http://localhost:5500

# 3. Run services (separate terminals; see backend/.env.example for WEBCHAT_TOKEN_SECRETS)
cd backend; uv run uvicorn app.entrypoints.api:app --port 8000
cd backend; uv run python -m app.entrypoints.worker
cd backend; uv run python -m app.entrypoints.agent_worker
cd widget; npm ci; npm run build
cd frontend; npm ci; npm run dev
cd backend; uv run python -m http.server 5500 -d ../widget/demo
```

- **Sample host page:** `http://localhost:5500/?key=<public_key>`
- **Admin inbox:** `http://localhost:5173`
- **Health & metrics:** `/health`, `/health/ready`, `/metrics` (runbook: [docs/ops/runbook.md](docs/ops/runbook.md))

```powershell
# Backend full suite & Playwright E2E
cd backend; uv run ruff check .; uv run pytest
cd e2e; npm ci; npx playwright test
```

</details>
