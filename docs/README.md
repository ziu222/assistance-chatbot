# Atlas Documentation Hub

Welcome to the Atlas engineering documentation. All documentation is organized by audience and architectural layer so engineers, operators, and reviewers can navigate from high-level architecture down to ADRs, runbooks, and evaluation datasets.

## Documentation Map

| Section | Purpose | Entry Point |
| --- | --- | --- |
| **Design Specifications** | End-to-end system designs across Steps 1–6 (Webchat → Agent → Orders/Multi-Channel → Shadow → Learning → Autopilot → Multilingual & Globalization) | [docs/design/README.md](design/README.md) |
| **Architecture Decision Records (ADRs)** | 23 immutable architectural decisions grouped into 5 domains (`ADR-0008` – `ADR-0040`) | [docs/adr/README.md](adr/README.md) |
| **Modular Guides** | Step-by-step operational & developer guides (pipeline walkthrough, local dev, channels, evals, deployment) | [docs/guides/README.md](guides/README.md) |
| **Evals & Test Datasets** | AI evaluation methodology, 4-pillar pipeline eval suite (Data/ETL, Model, Ops, Cost), statistical gates (Wilson CI / McNemar), `sim_shop` (595 multilingual tasks, 12 shops), Bitext adapter, and benchmark reports | [docs/evals/README.md](evals/README.md) |
| **Website Embed Recipes** | Platform-specific widget embedding guides (WordPress, Haravan, Sapo, Shopify, Wix, Webflow, HTML/SPA) | [docs/embed/README.md](embed/README.md) |
| **Operations & Runbooks** | Production health checks, AI kill-switch, secret rotation, outbox recovery, backup/restore | [docs/ops/runbook.md](ops/runbook.md) · [docs/runbooks/outbox.md](runbooks/outbox.md) |
| **Interactive Diagrams** | Explorable HTML architecture, Trust Ladder, and Autopilot Send-Gate diagrams | [Architecture](diagrams/atlas-architecture.html) · [Trust Ladder](diagrams/trust-ladder.html) · [Autopilot Pipeline](diagrams/autopilot-pipeline.html) |
| **Load & Benchmark Reports** | Smoke load-testing reports against PostgreSQL + Redis | [2026-11-20 Smoke Load](reports/2026-11-20-smoke-load.md) |

## Quick Navigation by Role

- **New Backend / Full-Stack Developer:** [System Architecture](../README.md#system-architecture) → [Local Development Guide](guides/02-local-development.md) → [ADR Index](adr/README.md).
- **Shop Operator / Integrator:** [Channel Integrations Guide](guides/03-channel-integrations.md) → [Website Embed Recipes](embed/README.md).
- **AI / Evaluation Engineer:** [Evals & Datasets Hub](evals/README.md) → [Running Evals Guide](guides/04-running-evals.md).
- **DevOps / SRE:** [Deployment & Release Guide](guides/05-deployment-and-release.md) → [Production Operations Runbook](ops/runbook.md) → [Security Policy](../SECURITY.md).
