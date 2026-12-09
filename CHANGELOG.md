# Changelog

All notable changes to Atlas are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/ziu222/assistance-chatbot/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ziu222/assistance-chatbot/releases/tag/v1.0.0
