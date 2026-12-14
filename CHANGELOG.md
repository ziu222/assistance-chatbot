# Changelog

All notable changes to Atlas are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.5.0] - 2026-12-14

### Added
- **Marketplace & Aggregator Chat Channel Adapters (Phase B7):**
  - Migration `0038_marketplace_chat_providers` expanding `channel_connections.provider` to support `shopee`, `tiktok`, `pancake_shopee`, and `pancake_tiktok` (#209).
  - Pure raw-body HMAC-SHA256 webhook verification & normalization (`integration/domain/marketplace_chat.py`) and public webhook endpoints `POST /webhooks/shopee`, `POST /webhooks/tiktok`, and `POST /webhooks/pancake` feeding `NormalizedChannelEvent` idempotently into `ReceiveInboundMessage` (#209).
  - Fernet-encrypted marketplace channel connection API (`POST /api/v1/channels/marketplace`, `env: sandbox | live`), `ShopeeChatSender` (`error_business`, `shop_bound_subaccount`, `429`), `TikTokChatSender`, and `PancakeChatSender` (`reply_inbox`) wired into `DeliveryWorker`, plus Marketplace Connect UI & Inbox provider filters (#209).
- **B5–B7 Hardening, Integration Tests & Offline Dirty-Data Evals:**
  - Added `/webhooks/shopee`, `/webhooks/tiktok`, and `/webhooks/pancake` to `UNAUTHENTICATED_POSTS` (16 KB pre-read body cap), per-IP webhook rate limiting (`WEBHOOK_PER_IP = 120`), trusted `public_origin` Shopee signature validation, external ID path-traversal sanitization (`_safe_id`), and URL percent-encoding in TikTok/Pancake senders (#210).
  - Added end-to-end PostgreSQL integration test suite (`tests/integration/test_marketplace_webhooks.py`) and offline Shopee/TikTok flash-sale dirty-data regression tests (`tests/unit/test_marketplace_eval_dirty_data.py`), and synced `README.md` / `README.vi.md` to mark Phases B1–B7 shipped (#210).

## [1.4.0] - 2026-12-14

### Added
- **Operate-Mode UI Redesign & Design System:** Tailwind CSS v4 design tokens, Light/Dark theme switcher, grouped Left Sidebar navigation (`Operations`, `Setup`, `Advanced`), and redesigned Inbox, Queue, Orders, Knowledge, Policy, Channels, Agent, Learning, Shadow, and Trace pages (#193, #194, #196).
- **ERP BLL Core Foundation (Phase B1–B3):**
  - 19-capability RBAC matrix (`shared/domain/rbac.py`), `MicroUsdBudget` FinOps value object, unified Business Error Catalog (`frontend/src/shared/domain/errors.ts`), and typed CQS `ActorContext` foundation (#195).
  - Workspace Readiness aggregate (`GET /api/v1/workspace/readiness`) and top-level `WorkspaceStatusBanner` (#197).
  - Service Desk Workbench summary (`GET /api/v1/conversations/workbench-summary`), per-conversation `ConversationDiagnostics` (`GET /api/v1/conversations/{id}/diagnostics`), and `ConversationDiagnosticsCard` (#198).
- **Conversational OMS Lite (Phase B4):** Migration `0035_oms_lite_snapshots`, immutable `order_audit_events`, catalog price/source snapshots, optimistic concurrency (`version`), CQS order handlers (`OrderFlowMode` + `redirected_external` marketplace handoff), and refreshed `OrdersPage` (#204).
- **Knowledge MDM, Shopee/TikTok Sandbox→Live Catalog Adapter & Policy Schedule Presets (Phase B5):** Migration `0036_catalog_mdm_credentials`, `SourceOwnershipRule` blocking local edits on synced catalog items (`409 source_managed_item`), `CatalogSourceHealth`, Fernet-encrypted write-only marketplace credentials, `TokenRefreshCoordinator` (`SELECT ... FOR UPDATE`), HMAC-SHA256 signers & product mappers for Shopee/TikTok, `SCHEDULE_PRESETS` (`GET /api/v1/policy/presets`), 6-topic onboarding, and Marketplace Sync UI (#205).
- **AI Trust Center, Channel-Aware Governance & ADR-0041 (Phase B6):** Migration `0037_channel_autopilot_cap`, `ChannelAutopilotCap` capping marketplace channels (`shopee`, `tiktok`, `pancake_*`) to `learning` (`channel_capped_to_learning`) pending owner-only `allow_marketplace_autopilot` opt-in (`Capability.AUTOPILOT_PROMOTE`), allowlisted link & Shopee 24h duplicate-reply compliance guards (`disallowed_external_link`, `duplicate_reply_24h`), expanded `ConversationDiagnostics` bottleneck classification, **Expert Diagnostics Drawer**, 4-level Trust Ladder header on `ShadowPage`, and `docs/adr/0041-erp-bll-and-channel-bounded-ai-governance.md` (#206).
- **Security Hardening & Threat Model:** Added `THREAT-MODEL.md`, ERP BLL + Marketplace architecture plan (`docs/design/08-erp-bll-and-marketplace-plan.md`), and Level-1 security audit remediations (#203).

## [1.3.0] - 2026-12-09

### Added
- **4-Pillar Pipeline Evaluation Suite & CI SLA Gate:** `backend/evals/pipeline/` (`metrics.py`, `default_sla.json`, `public_datasets.py`) and `run_pipeline_eval.py` measuring Data & ETL quality, Model & Output quality (11 dimensions + Wilson 95% CI), System & Operations (stage/step latencies, throughput, reliability), and Cost & Resource efficiency (tokens, prompt cache hit rate), with HuggingFace Bitext Customer Support adapter, `--offline-pipeline`, `--live-llm`, `--model` override, and PostgreSQL 17 CI SLA gating (#186, #187, #188).
- **Step 6 Completion (Phase 2):**
  - End-to-end `widget_hint` persistence (`VisitorClaims` `"loc"` claim → `NormalizedChannelEvent` → `ConversationRepository.add_if_no_open`), `INBOUND_LOCALE` metric moved to `PolicyStage._apply`, and `run_eval.py` locale/currency seeding (#185).
  - Cache-preserving Knowledge & FAQ `locale` metadata, grouping, and `filter_snapshot_by_locale()` helper (#190).
  - `PATCH /api/v1/tenant/localization` Eval Gate (`422 locale_eval_required`) requiring active `eval_cases` coverage before enabling new non-default locales in `autopilot_locales` (#190).
  - Expanded Admin SPA i18n (`vi`/`en`/`ja`) across Inbox controls and all 7 secondary Admin pages (`AgentPage`, `ChannelsPage`, `KnowledgePage`, `OrdersPage`, `ShadowPage`, `LearningPage`, `TracePage`) with locale-aware `formatTime()` (#185, #191).
- **Pipeline Optimization Benchmark Report:** Before/After 4-pillar metrics and CV summary in `docs/reports/2026-12-09-pipeline-optimization-report.md` (#189).

### Changed
- **LLM Model Tiering & Concise Drafts (Phase 1):** Routed `routes.classify` to `claude-haiku-5-5` (fallback `claude-sonnet-5` + `gpt-4.1-mini`), lowered `routes.draft` reasoning effort to `low`, tightened concise draft guidance (`PROMPT_VERSION = 2026-12-09.1`), and added 20 pure multi-word English customer-support markers to `en.toml` (-58.2% `classify` p95 latency, -34.8% output tokens, -34.4% per-run cost, -9.0 pp Bitext EN fallback with 0% VI regression) (#189).
- Added `claude-sonnet-4-6` and `claude-haiku-4-5` entries to `pricing.py` (#188).

## [1.2.0] - 2026-12-09

### Added
- **Multilingual & multi-currency schema (`0034`):** `default_locale`, `supported_locales`, `autopilot_locales`, `currency` on `tenants`, `ui_locale` on `users`, `locale`/`locale_source`/`locale_updated_at` on `conversations`, and `locale` on `faq_entries`/`knowledge_docs`/`eval_cases`, plus `LocalizedText` fallback resolution for `PolicyConfig` & `OrderFlowConfig` (#173).
- **Cache-preserving runtime & cross-lingual catalog search:** automatic conversation locale detection in `PolicyStage`, `<reply_policy convert_currency="false">` dynamic prompt suffix, `search_products(query, catalog_query)` union trigram matching, and currency/locale-aware `validate_draft` (#175).
- **Per-`(intent, locale)` SendGate & observability:** fail-closed `locale_pack_missing` / `locale_not_enabled` SendGate guards and low-cardinality `atlas_inbound_locale_total`, `atlas_send_gate_blocked_total`, and `atlas_retrieval_requests_total` metrics (#176).
- **Localization Admin APIs & Inbox controls:** `GET /api/v1/locales`, `GET/PATCH /api/v1/tenant/localization`, `PATCH /api/v1/auth/me/preferences`, `PATCH /api/v1/conversations/{id}/locale`, typed `frontend/src/shared/i18n/` (`vi`, `en`, `ja`), topbar UI switcher, Inbox locale badge & override, and `LocalizationCard` on `PolicyPage` (#177, #179, #181).
- **Widget i18n & `locale_hint`:** `data-lang`, `AtlasChat.setLocale()`, lazy-loaded `ja` dictionary, and `locale_hint` / `LocalizedText` greeting resolution on `POST /public/webchat/v1/sessions` while keeping `loader.js` at `≈ 2.3 kB` gzip (#178, #181).
- **Multilingual Evals:** 50 `en`/`ja` `sim_shop` tasks (595 total), locale-aware `validate.py`, `--locale` filter in `run_eval.py`, and currency-aware `scoring.py` (#180, #181).
- **Documentation & README redesign:** Step 6 audit report (`docs/reports/2026-12-09-step6-multilingual-audit.md`), 4 new section WebP banners, split-card/table layouts, and jsDelivr CDN image URLs (#181, #182, #183).

### Fixed
- Use tenant `currency` in post-send `check_bot_reply_amounts`, `draft_use.compare`, and `classify_staff_correction`, fix negative `format_minor_amount` sign placement, localize `policy.render` reopen fallback, and resolve widget `setLocale` pre-load race (#181).
- Ignore VND `đ`/`Đ` currency suffix during Vietnamese diacritic detection and add `スタッフにつないで` Japanese handoff phrase (#180).

## [1.1.0] - 2026-12-08

### Added
- **Widget inline mode:** mount the widget into a host element via `data-target` with a sanitized `data-height` (#148, #149).
- **Customer links:** link the same customer across channels from the conversation workspace, with automatic link cleanup on customer PII erasure (#150, #151, #153).
- **Order-flow learning suggestions:** weekly `order_confirmed` learning suggestion aggregator, API endpoints, and approval card on `OrderFlowTab` (#154, #155).
- **Agent runtime grounding improvements:** normalize product source names and flag multi-question order drafts (#152).
- **Expanded E2E & Eval coverage:** Playwright E2E specs for inbox lifecycle, customer links, PII erasure, and standalone chat (#156), plus 30 hard Vietnamese, multi-intent, and order edge-case eval tasks expanding the benchmark to 545 tasks across 23 categories (#157).
- **Multilingual & multi-currency domain foundation (Step 6):** ADR-0040 & design specification (#169), immutable `LocalePack` TOML registry (`vi`, `en`, `ja`) with hysteretic multi-script locale detector (#170), and ISO-4217 `CURRENCY_SPECS` amount extraction, `LocalePack`-driven rules, `claims_order_placed` guard, and E.164 phone extraction (#171).
- **Documentation & architecture diagrams:** bilingual English/Vietnamese README switcher, modular docs hub, and light/dark architecture, order-flow, multi-channel, module-boundary, and inbound-turn diagrams (#147, #166, #167, #168).
- **Synchronized version management:** `scripts/release/bump_version.py` and manifest/changelog verification in `scripts/release/validate_tag.py` and release workflows.

### Fixed
- Reset cached message timeline in Admin SPA after customer PII erasure (#156).
- Disable release asset upload in `sbom-action` for tag builds (#146).

## [1.0.0] - 2026-12-03

### Added
- Multi-tenant AI customer support & order platform across Webchat, Facebook Messenger, and Zalo OA.
- Embeddable Shadow DOM widget (`loader.js` < 2 kB gzip) with `window.AtlasChat` API, passive embed health signal, opt-in single-level wildcard origins, and standalone `/c/{public_key}` chat page.
- LLM evaluation regression gate (Wilson 95% CI, paired McNemar test, token/latency budgets).
- Supply-chain security & container publishing: CodeQL, Trivy SARIF, Gitleaks, `pip-audit`, `npm audit`, multi-stage non-root GHCR images with SPDX SBOM and SLSA Build Provenance.
- Automated Release Drafter, Release Gate, and SemVer GitHub Releases with SHA-256 checksums.

[Unreleased]: https://github.com/ziu222/assistance-chatbot/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ziu222/assistance-chatbot/releases/tag/v1.0.0
