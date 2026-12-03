# Atlas Modular Guides

Task-focused guides organized by workflow so you can jump straight to what you need without wading through design specs.

| # | Guide | Audience | What You Will Accomplish |
| --- | --- | --- | --- |
| **01** | [End-to-End Pipeline Walkthrough](01-test-pipeline.md) | Developer / Evaluator | Exercise the full widget ↔ outbox ↔ SSE ↔ inbox ↔ agent pipeline step by step. |
| **02** | [Local Development & Testing](02-local-development.md) | Developer | Set up Postgres + Redis, seed a shop, run all 3 backend processes, and run unit/integration/E2E tests. |
| **03** | [Channel Integrations (Webchat, Messenger, Zalo OA)](03-channel-integrations.md) | Operator / Integrator | Configure embed allowlists, wildcard opt-in, passive embed health, standalone `/c/{key}`, and encrypted Messenger/Zalo webhooks. |
| **04** | [Running AI Evaluations & Regression Gates](04-running-evals.md) | AI / Eval Engineer | Run `--fake` CI smoke gates, live LLM benchmarks, Wilson 95% CI, paired McNemar comparisons, and weak-group triage. |
| **05** | [Deployment, Observability & Releases](05-deployment-and-release.md) | DevOps / SRE | Run full-stack Docker Compose + Prometheus/Grafana, deploy the `$0` Live Demo stack, validate AWS Terraform IaC, and cut SemVer releases. |
