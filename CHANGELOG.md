# Changelog

All notable changes to Atlas are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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

[Unreleased]: https://github.com/ziu222/assistance-chatbot/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/ziu222/assistance-chatbot/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ziu222/assistance-chatbot/releases/tag/v1.0.0
