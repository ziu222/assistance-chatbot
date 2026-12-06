# Changelog

All notable changes to Atlas are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Multi-tenant AI customer support & order platform across Webchat, Facebook Messenger, and Zalo OA.
- Embeddable Shadow DOM widget (`loader.js` < 2 kB gzip) with `window.AtlasChat` API, passive embed health signal, opt-in single-level wildcard origins, and standalone `/c/{public_key}` chat page.
- LLM evaluation regression gate (Wilson 95% CI, paired McNemar test, token/latency budgets).
- Supply-chain security & container publishing: CodeQL, Trivy SARIF, Gitleaks, `pip-audit`, `npm audit`, multi-stage non-root GHCR images with SPDX SBOM and SLSA Build Provenance.
- Automated Release Drafter, Release Gate, and SemVer GitHub Releases with SHA-256 checksums.
- Widget inline mode: mount into a host element via `data-target` with a sanitized `data-height`.
- Customer links: link the same person across channels from the conversation workspace, with link cleanup on customer erasure.
