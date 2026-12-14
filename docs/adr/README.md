# Architecture Decision Records (ADRs)

This directory records significant architectural decisions made while building Atlas. Decisions are immutable once accepted and grouped below by architectural domain.

Use [0000-template.md](0000-template.md) when proposing a new ADR.

---

## 1. Core Pipeline, Queues & Realtime Reliability

| ADR | Title | Key Decision |
| --- | --- | --- |
| [ADR-0008](0008-queue-and-background-processing.md) | Queue & Background Processing | Durable PostgreSQL-backed debounced run queue with leases (`SKIP LOCKED`) instead of introducing Kafka/RabbitMQ early. |
| [ADR-0013](0013-idempotency-sequence-outbox.md) | Idempotency, Sequence & Outbox | Exactly-once inbound ingestion via unique index + gapless per-conversation `sequence` + transactional outbox in one DB transaction. |
| [ADR-0018](0018-realtime-sse-signals.md) | Realtime SSE Signals | Outbox relay fans out ID-only signals over Redis pub/sub to FastAPI SSE streams; REST remains the single source of truth. |

## 2. Security, Multi-Tenancy & Widget Isolation

| ADR | Title | Key Decision |
| --- | --- | --- |
| [ADR-0014](0014-tenant-context-customer-identity.md) | Tenant Context & Customer Identity | Strict server-side `TenantContext`, composite `(tenant_id, id)` foreign keys, and PostgreSQL Row-Level Security (RLS). |
| [ADR-0017](0017-widget-iframe-token-origin.md) | Widget Iframe, Token & Origin | Closed Shadow DOM loader (`< 2 kB` gzip), sandboxed `/w/{key}` iframe, signed Bearer JWTs (never over `postMessage`), and dynamic CSP `frame-ancestors`. |
| [ADR-0027](0027-cross-border-data-for-llm.md) | Cross-Border Data for LLM | Data minimization, PII scrubbing boundaries, and transparency rules before sending customer turns to external LLM APIs. |
| [ADR-0029](0029-minimal-staff-auth.md) | Minimal Staff Auth | DB-backed staff sessions via `__Host-sid` cookies with origin-checked CSRF protection and role-based access control (`owner`, `admin`, `agent`). |

## 3. AI Agent Runtime & Knowledge Architecture

| ADR | Title | Key Decision |
| --- | --- | --- |
| [ADR-0009](0009-versioned-templates-and-mode-ladder.md) | Versioned Templates & Mode Ladder | Immutable agent template versions and explicit progression across Manual → Shadow → Learning → Autopilot. |
| [ADR-0010](0010-own-agent-loop-deterministic-workflow.md) | Deterministic Agent Loop | Explicit, testable Python workflow loop with bounded tool calls rather than opaque autonomous agent frameworks. |
| [ADR-0015](0015-llm-provider-abstraction-and-failover.md) | LLM Provider Abstraction & Failover | Unified provider interface with circuit breaker and automatic failover between Anthropic and OpenAI routes. |
| [ADR-0021](0021-simple-knowledge-router.md) | Simple Knowledge Router | Deterministic PostgreSQL trigram search over structured FAQ, small docs, and product catalog before considering complex vector pipelines. |
| [ADR-0028](0028-prompt-layout-for-caching.md) | Prompt Layout for Caching | Stable prefix ordering (system prompt + knowledge block before dynamic conversation turns) to maximize LLM prompt cache hit rates. |
| [ADR-0030](0030-stateless-model-durable-knowledge.md) | Stateless Model, Durable Knowledge | Business facts, prices, inventory, and shop policies stay in versioned PostgreSQL releases — never fine-tuned into model weights. |
| [ADR-0034](0034-flexible-knowledge-sources.md) | Flexible Knowledge Sources | Support tolerant Vietnamese CSV uploads, Google Sheets scheduled sync, and starter knowledge packs with placeholder guards. |
| [ADR-0040](0040-multilingual-locale-packs-and-currency.md) | Multilingual Locale Packs, Multi-Currency & Safe Degradation | Decouple tenant/staff/conversation locales (BCP-47), centralize deterministic language rules in declarative `LocalePack` TOML files, support minor-unit ISO-4217 currencies without breaking prompt caching, and gate Autopilot per `(intent, locale)`. |

## 4. Conversation Policy & Trust Ladder

| ADR | Title | Key Decision |
| --- | --- | --- |
| [ADR-0031](0031-conversation-policy-before-agent.md) | Conversation Policy Before Agent | Evaluate business hours, paused state, and hard handoff rules deterministically in code before invoking any LLM. |
| [ADR-0032](0032-record-only-escalation-signals.md) | Record-Only Escalation Signals | Model escalation signals are recorded as structured trace steps and verified by code rather than granting direct state mutation. |
| [ADR-0033](0033-single-send-gate-for-automatic-messages.md) | Single Send Gate for Automatic Messages | `AgentRunner` is strictly draft-only; every automatic reply must pass one centralized, fail-closed 13-rule send gate. |
| [ADR-0037](0037-shadow-comparison-and-calibrated-judge.md) | Shadow Comparison & Calibrated Judge | Pair blind background drafts with human staff replies and calibrate an LLM Judge against golden labeled pairs before enabling Autopilot. |
| [ADR-0038](0038-learning-through-reviewed-knowledge-releases.md) | Learning Through Reviewed Knowledge Releases | Convert staff draft edits into reviewable knowledge candidates published in versioned releases gated by behavioral evals. |
| [ADR-0039](0039-per-intent-autopilot-behind-send-gate.md) | Per-Intent Autopilot Behind Send Gate | Enable Autopilot per proven intent with continuous post-send monitoring and automatic demotion on regressions or corrections. |
| [ADR-0041](0041-erp-bll-and-channel-bounded-ai-governance.md) | ERP BLL & Channel-Bounded AI Governance | Standardize CQS + 19-capability RBAC, isolate Catalog MDM sync from Chat delivery, cap marketplace providers to Learning (`ChannelAutopilotCap`) pending explicit owner opt-in, and enforce allowlisted links + 24h dedup in `SendGate`. |

## 5. Ordering & Multi-Channel Inbox

| ADR | Title | Key Decision |
| --- | --- | --- |
| [ADR-0035](0035-order-flow-and-order-requests.md) | Order Flow & Order Requests | Versioned order-collection flow producing structured order requests reviewed and confirmed in 1 click inside the inbox. |
| [ADR-0036](0036-unified-multichannel-inbox.md) | Unified Multi-Channel Inbox | Channel adapters normalize Webchat, Facebook Messenger, and Zalo OA into `NormalizedChannelEvent` and deliver replies via `outbound_deliveries` with Fernet-encrypted credentials. |
