# Design Specifications

Atlas was designed and built incrementally in **seven cohesive engineering steps**. Each specification defines the domain model, invariants, database schema, API contracts, failure modes, and verification strategy before implementation.

## Specification Roadmap

| Step | Document | Core Capabilities | Primary Backend Modules | Key ADRs |
| --- | --- | --- | --- | --- |
| **Step 1** | [01 — Webchat ↔ Inbox Inbound Pipeline](01-webchat-inbound-pipeline.md) | Isolated iframe widget (`/w/{key}`), signed Bearer JWTs, exact-once inbound ingestion, gapless sequence numbers, transactional outbox, signal-only Redis SSE hub, DB-backed staff auth | `identity`, `integration`, `customer`, `conversation`, `workers/outbox_relay` | `ADR-0013`, `ADR-0014`, `ADR-0017`, `ADR-0018`, `ADR-0029` |
| **Step 2** | [02 — Agent Runtime from Versioned Templates](02-agent-from-template.md) | Durable debounced run queue, versioned templates, deterministic agent loop, grounded FAQ/catalog retrieval, provider failover (Anthropic / OpenAI), policy engine, handoff summaries | `agent_management`, `agent_runtime`, `knowledge`, `conversation_policy`, `authoring` | `ADR-0008`, `ADR-0009`, `ADR-0010`, `ADR-0015`, `ADR-0021`, `ADR-0028`, `ADR-0030`, `ADR-0031`, `ADR-0032`, `ADR-0034` |
| **Step 2.5** | [03 — Order Flow & Unified Multi-Channel Inbox](03-order-flow-and-unified-inbox.md) | Structured order request capture, 1-click inbox confirmation, unified Webchat + Facebook Messenger + Zalo OA ingestion & `outbound_deliveries`, Fernet encrypted channel credentials | `orders`, `integration`, `outbound` | `ADR-0035`, `ADR-0036` |
| **Step 3** | [04 — Shadow Comparison & Calibrated Judge](04-shadow-comparison.md) | Blind background drafts paired with staff replies, calibrated LLM Judge scoring on golden pairs, owner labeling, readiness threshold calculation | `shadow` | `ADR-0037` |
| **Step 4** | [05 — Learning via Versioned Knowledge Releases](05-learning.md) | Drafts surfaced in inbox, edit tracking, knowledge candidates from staff edits, versioned knowledge releases gated by regression evals | `learning`, `knowledge` | `ADR-0038` |
| **Step 5** | [06 — Per-Intent Autopilot Behind Send Gate](06-autopilot.md) | 13-rule fail-closed send gate (`outbound/domain/gate.py`), per-intent promotion, post-send monitoring, automatic demotion on regressions or corrections | `outbound`, `agent_runtime` | `ADR-0033`, `ADR-0039` |
| **Step 6** | [07 — Multilingual, Multi-Currency & Production Resilience](07-multilingual-and-globalization.md) | 3-tier BCP-47 locale model, declarative `LocalePack` registry, minor-unit ISO-4217 currencies & E.164 phones, cache-preserving cross-lingual RAG & ONNX classifier circuit breakers, per-`(intent, locale)` Autopilot gating | `shared`, `agent_runtime`, `knowledge`, `orders`, `outbound` | `ADR-0040` |

## Architectural Reading Order

1. Start with **[01 — Webchat Inbound Pipeline](01-webchat-inbound-pipeline.md)** to understand tenant isolation, idempotency, and outbox-driven SSE.
2. Read **[02 — Agent from Template](02-agent-from-template.md)** and **[03 — Order Flow & Unified Inbox](03-order-flow-and-unified-inbox.md)** for the AI runtime and multi-channel model.
3. Read **[04](04-shadow-comparison.md) → [05](05-learning.md) → [06](06-autopilot.md)** in sequence for the complete **Manual → Shadow → Learning → Autopilot** trust ladder.
