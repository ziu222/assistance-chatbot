# Atlas Deployment Topologies

Deployment artifacts are isolated from application source code under `deploy/`:

| Directory | Purpose | Target Cost |
| --- | --- | --- |
| `deploy/local/` | Production-like Docker Compose stack (PostgreSQL pgvector 17, Redis, Alembic migrate init, REST server, outbox and delivery worker, optional `ai` profile for Agent worker, unprivileged Nginx frontend). | Local / Self-host |
| `deploy/free-stack/` *(Phase 3)* | Live demo blueprint on Vercel + Cloudflare + Render + Supabase PostgreSQL + Upstash Redis. | `$0 / month` |
| `deploy/aws/` *(Phase 3)* | Modular Terraform IaC for AWS ECS Fargate, RDS PostgreSQL 17, ElastiCache Redis, Secrets Manager, and GitHub OIDC. | Production AWS |
| `deploy/observability/` *(Phase 4)* | Prometheus scrape config + Grafana dashboard for Atlas `/metrics`. | Local / Cloud |

## Quick Start (Local Full Stack)

```bash
export WEBCHAT_TOKEN_SECRETS='{"k1":"replace-with-a-random-32-byte-secret"}'
docker compose -f deploy/local/compose.prod.yaml up --build -d
# With AI agent worker enabled (requires CLAUDE_API_KEY or OPENAI_API_KEY):
docker compose -f deploy/local/compose.prod.yaml --profile ai up --build -d
```
