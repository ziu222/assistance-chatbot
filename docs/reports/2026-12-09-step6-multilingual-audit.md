# Step 6 (ADR-0040) Code, Security & Quality Audit Report

- **Date:** 2026-12-09
- **Scope:** Multilingual, Multi-Currency & Production Resilience ([ADR-0040](../adr/0040-multilingual-locale-packs-and-currency.md), [07-multilingual-and-globalization.md](../design/07-multilingual-and-globalization.md))
- **Audit Method:** Subagent static/architecture review + `web-design-guidelines` & `vercel-react-best-practices` UI/React audit + unit test gap analysis.

---

## 1. Executive Summary

The core Step 6 architecture (3-tier BCP-47 locales, immutable `LocalePack` TOML registry, hysteretic detector, ISO-4217 minor-unit parser, `<reply_policy>` prompt cache preservation, `SendGate` `(intent, locale)` gating, Admin Localization APIs, Widget `data-lang`/`setLocale`, and `frontend/src/shared/i18n/`) is in place and passes architecture boundaries (`test_architecture.py`).

However, the audit identified **critical multi-currency/locale bugs (P0)** in post-send monitoring, staff correction diffing, widget locale synchronization, and eval scoring, as well as **missing UI & operational gates (P1/P2)** and **HTTP/integration unit test gaps**.

---

## 2. Findings & Remediation Status

### 2.1. P0 — Bugs & Broken Cross-Locale / Multi-Currency Flows

| ID | Area | Finding & Exact Location | Impact | Status |
|---|---|---|---|---|
| **P0-1** | Post-send monitoring | `check_bot_reply_amounts()` in `backend/src/app/modules/outbound/infrastructure/monitoring.py:306-348` calls `extract_amounts(content)` and `extract_amounts(rendered.text)` without `currency=...` (defaults to `VND`). | Non-VND tenants (`USD`, `JPY`, `THB`, `EUR`, `SGD`) fail amount extraction or mis-trigger `amount_conflict` demotions. | **Fixed in this PR** |
| **P0-2** | Staff correction diffing | `compare()` in `backend/src/app/modules/learning/domain/draft_use.py:57-72` and `classify_staff_correction()` in `outbound/domain/monitoring.py:37-48` default to `VND`, and `record_staff_correction_if_applicable()` (`outbound/infrastructure/monitoring.py:200`) does not pass `tenant.currency`. | Staff price corrections like `$25.50 -> $29.00` do not set `amount_changed=True` for Autopilot demotion. | **Fixed in this PR** |
| **P0-3** | Negative minor currency formatting | `format_minor_amount()` in `backend/src/app/shared/domain/currency.py:108-118` formats `-2550, "USD"` as `"$-25.50"` instead of `"-$25.50"`. | Broken negative display formatting for non-VND currencies. | **Fixed in this PR** |
| **P0-4** | Policy fallback text | `render()` in `backend/src/app/modules/conversation_policy/domain/policy.py:152-154` hardcodes `"khi shop mở cửa lại"` when `hours is None` regardless of conversation `locale`. | English/Japanese conversations without configured hours get mixed Vietnamese text in `{next_open}`. | **Fixed in this PR** |
| **P0-5** | Widget `setLocale()` race & `s.locale` | `widget/src/loader/loader.ts:152-157` posts `atlas:set_locale` before iframe `load` listener may be ready; `widget/src/app/App.tsx:65-78` ignores server-resolved `s.locale` from `POST /public/webchat/v1/sessions` and does not refresh `config.greeting` on `atlas:set_locale`. | Early `AtlasChat.setLocale()` calls can be dropped; `config.greeting` stays stale after locale switch. | **Fixed in this PR** |
| **P0-6** | Eval scoring currency | `score()` in `backend/evals/scoring.py:76,89` hardcodes `extract_amounts(..., currency="VND")`. | Multi-currency eval runs cannot score non-VND expected amounts. | **Fixed in this PR** |
| **P0-7** | `widget_hint` persistence | `public_webchat.py:243-290` resolves `locale_hint` for the session response, but does not persist it into `VisitorClaims` / `NormalizedChannelEvent` so `PolicyStage._apply` (`stage.py:117-123`) never passes `widget_hint` to `detect_conversation_locale()`. | `conversations.locale_source = 'widget_hint'` is unused at runtime when first message is short/neutral (`"OK"`, SKU). | **Fixed (Follow-up PR)** |
| **P0-8** | `INBOUND_LOCALE` coverage | `INBOUND_LOCALE` (`outbound/stage.py:445`) only increments inside `AutopilotStage.try_send` for `learning` mode drafts, skipping `manual`, `shadow`, and `PolicyStage`-handled turns. | `atlas_inbound_locale_total` undercounts total inbound traffic. | **Fixed (Follow-up PR)** |

### 2.2. P1 — Missing UI, Validation & Formatting Parity

| ID | Area | Finding & Exact Location | Impact | Status |
|---|---|---|---|---|
| **P1-1** | Locale-aware date/time formatting | `frontend/src/shared/lib/format.ts:1-9` hardcodes `Intl.DateTimeFormat("vi-VN", ...)`. | Staff using `en` or `ja` UI still see Vietnamese date/time formatting. | **Fixed in this PR** |
| **P1-2** | Tenant Localization Settings UI | `frontend/src/entities/localization/api.ts` defines `useTenantLocalization` and `useUpdateTenantLocalization`, but zero UI pages render them. | Owners/admins cannot configure `default_locale`, `supported_locales`, `autopilot_locales`, or `currency` from the Admin SPA. | **Fixed in this PR** (added `LocalizationCard` in `PolicyPage.tsx`) |
| **P1-3** | Full Admin SPA string translation | `frontend/src/shared/i18n/messages/{vi,en,ja}.ts` now covers topbar, nav, Inbox list/workspace controls, localization settings, and primary page headings/tabs/states across `AgentPage`, `ChannelsPage`, `KnowledgePage`, `OrdersPage`, `ShadowPage`, `LearningPage`, and `TracePage` (with locale-aware `formatTime()`). | Switching `ui_locale` to `en`/`ja` translates navigation, Inbox, localization settings, and primary shells across all Admin pages while preserving exact `vi` labels for E2E tests. | **Fixed (Phase 2 PR)** |
| **P1-4** | `PATCH /tenant/localization` eval gate | `identity/presentation/http/localization.py:54-94` checks `supported_locales` and `order_claim_patterns`, and now verifies active `eval_cases` coverage per newly enabled non-default locale before allowing it in `autopilot_locales`. | Server blocks unverified non-default locales at config save time (`422 locale_eval_required`) in addition to `SendGate`. | **Fixed (Phase 2 PR)** |
| **P1-5** | `run_eval.py` locale & currency wiring | `backend/evals/run_eval.py:152-321` does not yet seed `shop.json` locale/currency or set `conversations.locale` / `tenants.autopilot_locales` per task when running live evals. | Live `run_eval.py --autopilot --locale en` requires manual DB locale setup or will hit `locale_not_enabled`. | **Fixed (Follow-up PR)** |

### 2.3. P2 — Production Scale Roadmap (Design Doc §6.2–§6.3, §7)

- **ONNX INT8 Multilingual Classifier + Circuit Breaker** (§6.3, §7): `AgentRunner._classify` currently routes 100% through LLM; ONNX INT8 (`>= 0.85` confidence, 3-error / 60s circuit breaker) and `atlas_classifier_*` metrics remain to be added when traffic volume warrants CPU offload.
- **Hybrid `pg_trgm` + `pgvector` (`BAAI/bge-m3`)** (§6.2 Level 2): `search_catalog` implements Level 1 (`query` + `catalog_query` union on `pg_trgm`). Vector hybrid search behind `ENABLE_MULTILINGUAL_VECTOR_SEARCH` with `50 ms` timeout fallback is deferred until catalog translation miss rate exceeds threshold (ADR-0040).
- **Knowledge / FAQ `locale` filtering (Done in Phase 2):** `SnapshotItem`, `list_entries`, `create_entry`, `update_entry`, `render_knowledge(..., default_locale=...)` and `filter_snapshot_by_locale()` now carry and group `locale` metadata while preserving a single static ADR-0028 cache prefix per release.

---

## 3. Unit Test Gaps Addressed in This PR

1. **HTTP & Auth/CSRF/RBAC tests (`backend/tests/unit/test_localization_http.py`):**
   - Exercises `GET /api/v1/locales`, `GET/PATCH /api/v1/tenant/localization` (including `autopilot.manage` owner-only enforcement and `422` validation), `PATCH /api/v1/auth/me/preferences`, `PATCH /api/v1/conversations/{id}/locale`, and `POST /public/webchat/v1/sessions` (`locale_hint` + `LocalizedText` greeting resolution).
2. **Multi-currency Monitoring & Domain Edge-Case tests (`backend/tests/unit/test_monitoring_multicurrency.py`):**
   - Exercises `draft_use.compare(..., currency="USD")`, `classify_staff_correction(..., currency="USD")`, `check_bot_reply_amounts()` currency loading, `format_minor_amount(-2550, "USD")`, `policy.render(..., locale="en")` when `hours=None`, and `evals/scoring.py` `score(..., currency="USD")`.
3. **Frontend & Widget Unit Tests:**
   - `frontend/src/shared/lib/format.test.ts`: locale-aware `formatTime()` for `vi`, `en`, `ja`.
   - `widget/src/loader/options.test.ts` & `widget/src/app/i18n.test.ts`: `setLocale` queue replay and lazy `ja` loading.
