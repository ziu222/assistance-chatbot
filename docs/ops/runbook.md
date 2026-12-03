# Atlas Production Operations & Incident Runbook

## 1. Health Checks & Metrics Endpoints

| Service | Endpoint | Expected |
| --- | --- | --- |
| Backend REST Server | `GET /healthz` | `200 {"status":"ok"}` |
| Backend Metrics | `GET /metrics` (port `8000`) | Prometheus text format |
| Outbox & Delivery Worker | `GET /metrics` (port `9101`) | `outbox_unpublished_count`, `outbox_oldest_age_seconds` |
| Agent Worker | `GET /metrics` (port `9102`) | `agent_runs_total`, `llm_request_duration_seconds`, `llm_cost_micro_total` |

Start local observability dashboard:
```bash
docker compose -f deploy/local/compose.prod.yaml -f deploy/local/compose.observability.yaml up -d
# Grafana: http://localhost:3000  |  Prometheus: http://localhost:9090
```

## 2. Emergency AI Kill Switch

If an LLM provider degrades, returns unexpected replies, or exceeds budget:
1. **Per-tenant kill switch:** Disable AI in the Admin UI (**AI Agent** / **Autopilot**) or via `PATCH /api/v1/tenants/me/ai-settings`.
2. **Provider-wide failover / disable:** Set `LLM_DISABLED_PROVIDERS=anthropic` (or `openai`) in environment variables / AWS Secrets Manager and restart `agent-worker`. Atlas automatically routes to the remaining healthy provider.
3. **Stop automated outbound replies only:** Stop `agent-worker`; human staff can continue replying to Webchat, Messenger, and Zalo OA conversations normally because `api` and `worker` (OutboxRelay + DeliveryWorker) remain unaffected.

## 3. Secret Rotation

### `WEBCHAT_TOKEN_SECRETS` (Zero-downtime JWT signing rotation)
1. Add a new key ID alongside the existing key:
   - `WEBCHAT_TOKEN_SECRETS={"k1":"<old>","k2":"<new-32b-secret>"}`
   - `WEBCHAT_TOKEN_KID=k2`
2. Roll out `api`. New visitor sessions sign with `k2` while existing tokens signed with `k1` continue verifying.
3. After `WEBCHAT_TOKEN_TTL_SECONDS` (default 7 days), remove `k1` and redeploy.

### `CHANNEL_CREDENTIALS_KEY` (Fernet key for Messenger / Zalo OA)
1. Generate a new 32-byte URL-safe base64 Fernet key (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
2. Re-encrypt existing `channel_connections.credentials_encrypted` rows in a maintenance transaction (or have shop owners re-submit credentials on **ChannelsPage**).

## 4. Triage: Outbox / Delivery Queue Backlog

Symptoms: `outbox_unpublished_count > 50` or `outbox_oldest_age_seconds > 60`.
1. Verify only **one** instance of `app.entrypoints.worker` is running (`OutboxRelay` is single-leader).
2. Check Redis connectivity (`redis-cli ping`) and PostgreSQL locks (`pg_stat_activity`).
3. Inspect `outbound_deliveries` rows stuck in `retry` or `failed` to distinguish Meta/Zalo API outages from expired page/OA tokens.

## 5. Release Rollback & Database Migration Safety

1. **Application rollback:** Pin `ATLAS_BACKEND_IMAGE` / `ATLAS_FRONTEND_IMAGE` back to the previous SemVer tag (e.g. `ghcr.io/ziu222/assistance-chatbot-backend:1.0.0`) and redeploy.
2. **Schema rollback (only if strictly required):**
   ```bash
   alembic current
   alembic downgrade -1
   ```
   Always take a fresh PostgreSQL snapshot before running `alembic downgrade`.

## 6. PostgreSQL Backup & Restore Drill

- **Managed (AWS RDS / Supabase):** Automated daily snapshots (7-day retention on AWS RDS Terraform blueprint).
- **Self-hosted Docker:**
  ```bash
  # Backup
  docker compose -f deploy/local/compose.prod.yaml exec -T postgres pg_dump -U atlas -Fc atlas > atlas-$(date +%F).dump
  # Restore into a clean database
  pg_restore -U atlas -d atlas --clean --if-exists atlas-YYYY-MM-DD.dump
  ```
