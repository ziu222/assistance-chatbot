"""Metric Prometheus (thiết kế §13.2). Nhãn không chứa tenant/visitor/key để tránh bùng nhãn và
lộ định danh."""

from prometheus_client import Counter, Gauge, Histogram

from app.shared.domain.locale_pack import load_locale_packs, primary_language_subtag

INBOUND_MESSAGES = Counter(
    "inbound_messages_total", "Inbound messages by outcome", ["result", "reason"]
)
RATE_LIMITED = Counter("rate_limited_total", "Requests rejected by rate limit", ["scope"])
DB_TX_RETRIES = Counter("db_tx_retries_total", "Transactions retried after DB conflict")
HTTP_DURATION = Histogram(
    "http_request_duration_seconds", "HTTP latency by route template", ["route", "method"]
)
SSE_CONNECTIONS = Gauge("sse_connections", "Open SSE streams", ["audience"])
SSE_RESYNC = Counter("sse_resync_total", "Resync events forced on clients")
OUTBOX_UNPUBLISHED = Gauge("outbox_unpublished_count", "Outbox events not yet published")
OUTBOX_OLDEST_AGE = Gauge("outbox_oldest_age_seconds", "Age of the oldest unpublished event")
OUTBOX_PUBLISH_LAG = Histogram(
    "outbox_publish_lag_seconds",
    "published_at - created_at",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30, 60),
)

# Bước 2: hàng đợi agent (ADR-0008)
AGENT_RUN_REQUESTS = Counter(
    "agent_run_requests_total", "Agent run requests processed by outcome", ["outcome"]
)
AGENT_RUN_REQUEST_LAG = Histogram(
    "agent_run_request_lag_seconds",
    "Delay between due_at and claim",
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30),
)
DEBOUNCE_COALESCED = Histogram(
    "agent_debounce_coalesced_messages",
    "Customer messages handled by one run",
    buckets=(1, 2, 3, 5, 8, 13),
)

# Agent runtime (bước 2.5)
AGENT_RUNS = Counter("agent_runs_total", "Agent runs by status", ["status", "skip_reason"])
AGENT_RUN_DURATION = Histogram(
    "agent_run_duration_seconds",
    "Wall time of one agent run",
    buckets=(0.05, 0.25, 1, 2, 5, 10, 20, 40, 60),
)
AGENT_DRAFTS = Counter("agent_drafts_total", "Drafts saved", ["grounded", "needs_human"])
AGENT_NO_LLM = Counter("agent_no_llm_total", "Runs finished without calling an LLM")

# Lớp provider LLM (ADR-0015)
LLM_REQUESTS = Counter(
    "llm_requests_total", "LLM calls by outcome", ["provider", "model", "outcome"]
)
LLM_FAILOVER = Counter(
    "llm_failover_total",
    "Requests served by a later target after an earlier one failed",
    ["from_provider", "to_provider", "reason"],
)
LLM_CIRCUIT_OPEN = Gauge(
    "llm_circuit_open", "1 if the provider circuit is not closed", ["provider"]
)
LLM_LATENCY = Histogram(
    "llm_request_duration_seconds",
    "Latency of successful LLM calls",
    ["provider"],
    buckets=(0.25, 0.5, 1, 2, 4, 8, 16, 30, 60),
)
LLM_TOKENS = Counter("llm_tokens_total", "LLM tokens by kind", ["provider", "kind"])
LLM_COST_MICRO = Counter("llm_cost_micro_total", "LLM cost in micro-USD", ["provider"])
SHADOW_COMPARISONS = Counter(
    "shadow_comparisons_total", "Shadow drafts compared with staff replies", ["status", "verdict"]
)
SHADOW_PAIRING_LAG = Histogram(
    "shadow_pairing_lag_seconds",
    "Time from the staff reply to its comparison",
    buckets=(60, 180, 600, 1800, 3600, 21600, 86400),
)

# Bước 5: Autopilot (thiết kế 06 §7)
AUTOPILOT_SENT = Counter(
    "atlas_autopilot_sent_total", "Autopilot replies sent to customers", ["intent"]
)
AUTOPILOT_BLOCKED = Counter(
    "atlas_autopilot_blocked_total", "Autopilot drafts blocked by the send gate", ["reason"]
)
AUTOPILOT_DEMOTED = Counter(
    "atlas_autopilot_demoted_total", "Autopilot intents demoted back to learning", ["reason"]
)

# Bước 6: Đa ngôn ngữ & quan sát chịu lỗi (thiết kế 07 §7 — cardinality thấp)
INBOUND_LOCALE = Counter(
    "atlas_inbound_locale_total",
    "Inbound conversations processed by locale (unregistered mapped to other)",
    ["locale"],
)
SEND_GATE_BLOCKED = Counter(
    "atlas_send_gate_blocked_total",
    "Automatic sends blocked by SendGate by reason",
    ["reason"],
)
RETRIEVAL_REQUESTS = Counter(
    "atlas_retrieval_requests_total",
    "Catalog retrieval requests by mode",
    ["mode"],
)


def locale_metric_label(locale: str | None) -> str:
    """Chuẩn hóa nhãn `locale` cho Prometheus: chỉ giữ mã có trong `LocalePack`, còn lại 'other'."""
    subtag = primary_language_subtag(locale)
    if subtag and subtag in load_locale_packs():
        return subtag
    return "other"
