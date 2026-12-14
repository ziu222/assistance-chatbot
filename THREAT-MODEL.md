# Threat model: Atlas (parrotfish)
<!-- threat-model-format: 1 -->

## System
Atlas is a multi-tenant AI customer support and conversational order platform built as a FastAPI modular monolith (`backend/`), React Admin Inbox SPA (`frontend/`), and Shadow-DOM embeddable webchat widget (`widget/`), backed by PostgreSQL 17, Redis, and background workers (`outbox_relay`, `agent_worker`). Production configurations live under `deploy/`, while `backend/tests/`, `backend/evals/`, and `e2e/` do not ship in production containers.

## Principals
- P1 Anonymous internet caller: Unauthenticated HTTP client hitting public webchat pages, webhooks, and login endpoints. Controls: HTTP headers (`Origin`, `Referer`, `X-Forwarded-For`, webhook signatures), query params, and JSON bodies up to 16 KB. Trusted for: nothing.
- P2 Webchat visitor: Unauthenticated end-user holding a server-signed HS256 JWT (`tid`, `cid`, `vid`). Controls: chat text (`client_message_id`, `text`), `locale_hint`, and handoff clicks. Trusted for: reading/writing only their own latest open webchat conversation.
- P3 Marketplace / channel webhook caller: External platform (Meta Messenger, Zalo OA; planned Shopee, TikTok Shop, Pancake) pushing inbound events. Controls: webhook headers/signatures and JSON payloads. Trusted for: nothing until cryptographic signature matches the active `channel_connections` secret.
- P4 Staff operator (`agent` / `staff`): Authenticated tenant employee via `__Host-sid` session cookie. Controls: inbox replies, handoffs, customer links, order fulfillment edits/confirmations. Trusted for: reading/acting within their own `tenant_id` up to `STAFF_CAPABILITIES`.
- P5 Tenant Admin (`admin`) / Owner (`owner`): Authenticated tenant administrator/owner. Controls: channel credentials, widget `allowed_origins`, AI settings/budget caps, knowledge/catalog sources, PII erasure, and (`owner` only) Autopilot promotion. Trusted for: managing their own tenant configuration.
- P6 External LLM / catalog providers: Anthropic, OpenAI, Google Sheets, and planned Shopee/TikTok APIs. Controls: model JSON outputs, tool call arguments, external catalog titles/descriptions/prices. Trusted for: nothing without schema and deterministic validation (`validate_draft`, `normalize`).

## Assets
- A1 Multi-tenant conversation, customer PII, and order data (`messages`, `customers`, `order_requests`) isolated by `tenant_id`.
- A2 Encrypted third-party channel and marketplace credentials (`channel_connections.credentials_encrypted`, `CHANNEL_CREDENTIALS_KEY`, `WEBCHAT_TOKEN_SECRETS`).
- A3 Financial & reputation integrity: quoted product prices, currencies (ISO-4217 minor units), and prevention of unauthorized automated replies or marketplace shop bans.
- A4 LLM spending caps (`daily_cost_cap_micro`, `MicroUsdBudget`) and service availability.

## Wanted
- W1 Cross-tenant read, write, or credential/session confusion across tenant boundaries (`tenant_id` bypass). Where: S1, S2, S4, S5. Why: multi-tenant isolation is the primary security invariant (assumed).
- W2 Authentication, RBAC capability (`staff`/`agent` < `admin` < `owner`), or CSRF bypass on staff/admin APIs. Where: S1, S5. Why: prevents privilege escalation and unauthorized PII erasure, channel edits, or Autopilot changes (assumed).
- W3 Cryptographic verification bypass, pre-auth resource exhaustion, or replay/spoofing on webhooks and public webchat/widget boundaries. Where: S2, S3. Why: endpoints are internet-exposed to P1–P3 (assumed).
- W4 Prompt injection or untrusted catalog/message input bypassing `validate_draft` or `SendGate` (`send_decision`) to leak instructions, emit arbitrary HTML/URLs, quote ungrounded prices, or auto-send on gated channels. Where: S6, S7. Why: prevents financial loss and platform policy bans (assumed).
- W5 Secret exposure in API responses, logs, URLs, or container/deployment configurations. Where: S2, S5, S8. Why: protects long-lived channel OAuth secrets and signing keys (assumed).

## Not wanted
- N1 Lack of PostgreSQL Row-Level Security (RLS) enforcement as a standalone finding while `ADR-0014` explicitly defers RLS in favor of `tenant_id` scoping + composite `(tenant_id, id)` FKs.
  Reason: known deferred defense-in-depth item. Source: `docs/adr/0014-tenant-context-customer-identity.md`.
- N2 Cross-border LLM data compliance / legal procedures tracked under `ADR-0027` (must be finalized before live customer rollout).
  Reason: tracked architectural/legal gate. Source: `docs/adr/0027-cross-border-data-for-llm.md`.

## Validation
- V1 Every finding must name the lower-trust principal, entry route/function, bypassed or missing control with exact `path:line`, and concrete boundary impact.
- V2 Verify backend changes offline with `cd backend && uv run pytest tests/unit -q` and `uv run ruff check .`; verify frontend with `cd frontend && npm test && npm run typecheck`.

## Surfaces

### S1 Staff Auth, Inbox & ERP BLL APIs
- paths: `backend/src/app/modules/identity/**`, `backend/src/app/modules/inbox/**`, `backend/src/app/modules/workspace/**`, `backend/src/app/modules/orders/**`, `backend/src/app/modules/customer/**`, `backend/src/app/shared/application/bll.py`, `backend/src/app/shared/domain/rbac.py`
- reached by: P1 (login only), P4, P5
- input: `__Host-sid` cookie, `Origin` and `X-Requested-With` headers, JSON command/query payloads, pagination cursors.
- invariants:
  - I1 Every non-GET staff route enforces `Csrf` (`Origin == staff_origin` and `X-Requested-With`). Enforced: `backend/src/app/modules/identity/presentation/http/auth.py` `require_csrf`.
  - I2 Tenant ID is derived strictly from DB-backed session (`__Host-sid` SHA-256 lookup), never from request body/query. Enforced: `backend/src/app/modules/identity/infrastructure/staff_sessions.py` `actor_for_session`.
  - I3 Capabilities follow `staff` (`agent`) < `admin` < `owner` hierarchy and every SQL query filters by `tenant_id`. Enforced: `backend/src/app/shared/domain/rbac.py` `parse_role`, `backend/src/app/modules/identity/domain/authorization.py` `authorize`.
- sinks: SQL reads/writes, customer PII erasure, order state transitions, SSE stream subscription.

### S2 External Channel Webhooks & Credential Management
- paths: `backend/src/app/modules/integration/presentation/http/channels.py`, `backend/src/app/modules/integration/presentation/http/messenger_webhook.py`, `backend/src/app/modules/integration/presentation/http/zalo_webhook.py`, `backend/src/app/modules/integration/domain/*.py`, `backend/src/app/modules/integration/infrastructure/messenger/**`, `backend/src/app/modules/integration/infrastructure/zalo/**`, `backend/src/app/shared/infrastructure/crypto.py`
- reached by: P1, P3, P5
- input: webhook headers (`X-Hub-Signature-256`, `X-ZEvent-Signature`), raw JSON bodies (`<= 16 KB`), channel tokens/secrets from P5.
- invariants:
  - I4 Unauthenticated POST webhooks enforce `16 KB` body limit and `application/json` before parsing. Enforced: `backend/src/app/shared/presentation/http_errors.py` `_guard_body`.
  - I5 Inbound webhooks verify constant-time cryptographic signatures against active connection secrets before message ingestion. Enforced: `backend/src/app/modules/integration/domain/messenger.py` `verify_signature`, `backend/src/app/modules/integration/domain/zalo.py` `verify_zalo_signature`.
  - I6 Channel secrets are Fernet-encrypted at rest and never serialized in HTTP responses or logs. Enforced: `backend/src/app/shared/infrastructure/crypto.py` `encrypt_json`, `backend/src/app/modules/integration/infrastructure/channels.py` `_to_summary`.
- sinks: `ReceiveInboundMessage`, Fernet decryption, `channel_connections` storage.

### S3 Public Webchat & Embeddable Widget
- paths: `backend/src/app/modules/integration/presentation/http/public_webchat.py`, `backend/src/app/modules/integration/infrastructure/webchat/**`, `widget/src/**`
- reached by: P1, P2
- input: `public_key`, `Origin`/`Referer` headers, HS256 `Bearer` JWT, `client_message_id`, message text, widget `data-*` attributes.
- invariants:
  - I7 Visitor tokens require HS256 pinning, valid `kid`, and `>= 32`-byte secret; `tenant_id`/`connection_id`/`visitor_id` come only from verified claims. Enforced: `backend/src/app/modules/integration/infrastructure/webchat/token.py` `TokenSigner.verify`.
  - I8 `/w/{key}` sets dynamic `frame-ancestors` (fail-closed `'none'` when empty) and `/c/{key}` enforces `frame-ancestors 'none'` + `X-Frame-Options: DENY`. Enforced: `backend/src/app/modules/integration/presentation/http/public_webchat.py` `iframe_page`, `standalone_chat_page`.
  - I9 `loader.ts` keeps visitor tokens inside the iframe and targets exact `origin` in `postMessage`. Enforced: `widget/src/loader/loader.ts` `setOpen`.
- sinks: rate limiter, SSE hub, `ReceiveInboundMessage`, DOM attributes/styles in `loader.ts`.

### S4 Knowledge, Catalog Sources & Authoring
- paths: `backend/src/app/modules/knowledge/**`, `backend/src/app/modules/authoring/**`
- reached by: P4, P5, P6
- input: CSV uploads (`<= 2 MB`), Google Sheets `spreadsheet_id`/`range`, marketplace catalog payloads.
- invariants:
  - I10 Sheets fetcher restricts requests strictly to fixed Google OAuth/Sheets hosts with regex-validated IDs. Enforced: `backend/src/app/modules/knowledge/infrastructure/sheets.py` `fetch_values`.
  - I11 Catalog normalizer strips promotional brackets/hashtags/emoji from `search_text` and retains only sale price (`price_vnd`). Enforced: `backend/src/app/modules/knowledge/domain/catalog_source.py` `from_market_listing`.
- sinks: `httpx` outbound calls, `catalog_items` upsert, `knowledge_releases`.

### S5 Agent Management, Policy, Shadow & Learning Governance
- paths: `backend/src/app/modules/agent_management/**`, `backend/src/app/modules/conversation_policy/**`, `backend/src/app/modules/shadow/**`, `backend/src/app/modules/learning/**`
- reached by: P4 (read), P5
- input: template/mode updates with optimistic `version`, policy rules, shadow labels, knowledge release promotions.
- invariants:
  - I12 Agent updates require optimistic locking (`expected_version`) and `admin`/`owner` authorization. Enforced: `backend/src/app/modules/agent_management/presentation/http/agents.py` `update_agent`.
- sinks: `agents`, `policy_releases`, `learning_signals`.

### S6 Agent Runtime & LLM Boundary
- paths: `backend/src/app/modules/agent_runtime/**`
- reached by: P2, P3, P6 (indirectly via stored messages and catalog/tool results)
- input: customer messages, catalog descriptions/titles, LLM JSON and tool call arguments.
- invariants:
  - I13 Tool calls validate strict schemas and bind `tenant_id` from the run context, never from LLM arguments. Enforced: `backend/src/app/modules/agent_runtime/tools.py` `run_tool`.
  - I14 Every AI draft passes deterministic `validate_draft` checks for valid source IDs, HTML/URL allowlist, ISO-4217 amounts, and no order-placement claims. Enforced: `backend/src/app/modules/agent_runtime/validation.py` `validate_draft`.
- sinks: LLM provider APIs, `agent_drafts` persistence.

### S7 Outbound SendGate & Channel Delivery
- paths: `backend/src/app/modules/outbound/**`, `backend/src/app/workers/**`
- reached by: P5 (Autopilot config), P6 (AI drafts), workers
- input: `AiGateInput`, channel capabilities, delivery outcomes.
- invariants:
  - I15 `send_decision` fails closed on missing kill switch, unpromoted intent/locale, `config_changed`, `not_grounded`, `needs_human`, active order flow, stale sequence, unsupported provider, or `catalog_stale`. Enforced: `backend/src/app/modules/outbound/domain/gate.py` `send_decision`.
  - I16 Only `owner` may enable/disable/pause Autopilot intents. Enforced: `backend/src/app/modules/outbound/presentation/http/autopilot.py` `enable`, `disable`, `pause`.
- sinks: `messages` insertion, `outbound_deliveries`, external Messenger/Zalo HTTP APIs.

### S8 Edge Proxy, Container & CI/CD Deployment
- paths: `frontend/nginx.conf`, `backend/Dockerfile`, `deploy/**`, `.github/workflows/**`
- reached by: P1
- input: external HTTP traffic, container/workflow build inputs.
- invariants:
  - I17 Container images run as non-root user `atlas` and strip `server_tokens` with `X-Frame-Options: DENY` and `nosniff`. Enforced: `backend/Dockerfile`, `frontend/nginx.conf`.
- sinks: `/metrics` internal endpoint, reverse-proxy forwarding, GitHub Actions release/security gates.

## Global invariants
- G1 Unauthenticated POST routes on `/public/`, `/api/v1/auth/login`, `/webhooks/messenger`, `/webhooks/zalo` enforce `application/json` and `<= 16 KB` `Content-Length` before reading body. Enforced: `backend/src/app/shared/presentation/http_errors.py` `_guard_body`.
- G2 Passwords use `argon2id` with dummy-hash equalization on unknown emails; sessions use 256-bit random tokens stored as SHA-256 digests. Enforced: `backend/src/app/modules/identity/infrastructure/passwords.py` `verify_password`, `backend/src/app/modules/identity/infrastructure/staff_sessions.py` `create_session`.
