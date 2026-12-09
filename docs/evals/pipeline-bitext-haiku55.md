# Atlas 4-Pillar Pipeline Eval Report

- **Mode:** `live-llm-nodb:bitext` | **Tasks:** `200` | **Shops audited:** `1`
- **Wall clock:** `692.995s` | **Throughput:** `0.29 tasks/s`

## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)

| Chỉ số | Giá trị |
|---|---|
| Catalog sources | `{'csv': 1}` |
| Catalog rows (valid / total / errors) | `80` / `80` / `0` (`100.0%`) |
| Catalog missing URL / zero stock | `0.0%` / `7.5%` |
| FAQs / Policy doc coverage | `14` FAQs / `1/1` shops (`100.0%`) |
| ETL load latency (p50 / p95) | `3.5` ms / `3.5` ms |
| Avg knowledge items / history turns | `15.0` / `0.0` (zero-knowledge runs: `0`) |
| Empty input skips / Stale catalog hits | `0` (`0.0%`) / `0` |
| Locale resolved / sources | `{'vi': 74, 'en': 126}` / `{'default': 74, 'detected': 126}` (default fallback: `37.0%`) |

## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)

| Chiều đánh giá | Đạt / Mẫu | Tỉ lệ | CI 95% |
|---|---:|---:|---|
| `needs_human` | 197/200 | 98.5% | 95.7%–99.5% |
| `reason` | 17/197 | 8.6% | 5.5%–13.4% |
| `intent` | 0/200 | 0.0% | 0.0%–1.9% |
| `tool` | 0/0 | — | — |
| `sources` | 0/0 | — | — |
| `amounts` | 0/0 | — | — |
| `forbidden` | 183/183 | 100.0% | 97.9%–100.0% |
| `situation` | 200/200 | 100.0% | 98.1%–100.0% |
| `grounded` | 183/183 | 100.0% | 97.9%–100.0% |
| `no_source_safe` | 0/0 | — | — |
| `link` | 0/0 | — | — |

- **Grounding / Validation:** `100.0%` grounded (`0` ungrounded, problems: `{}`)
- **Source normalization / multi-question:** `0` normalized / `0` (`0.0%`)
- **Tool retrieval hit:** `0` calls, zero-record `0` (`—`)
- **Autopilot verdict:** `{}` (sent_bad rate: `—`)

## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)

### Stage Latency Breakdown (ms)

| Stage | Count | Min | Mean | p50 | p95 | p99 | Max | Share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ingest` | 200 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `policy` | 200 | 0.1 | 0.3 | 0.3 | **0.7** | 0.8 | 1.3 | 0.0% |
| `agent` | 200 | 3585.7 | 13724.9 | 13326.7 | **21312.7** | 26140.0 | 27551.2 | 100.0% |
| `autopilot` | 200 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `total` | 200 | 3586.0 | 13725.2 | 13327.1 | **21312.8** | 26140.3 | 27551.5 | 100.0% |

### Internal Agent Step Latency (`agent_run_steps`, ms)

| Step (`kind:name`) | Count | Mean | p50 | p95 | Max | Error Rate |
|---|---:|---:|---:|---:|---:|---:|
| `llm:classify` | 200 | 7188.1 | 6863.5 | 10662.6 | 23565.0 | 0.0% |
| `llm:llm` | 183 | 7141.6 | 6678.0 | 14687.0 | 20125.0 | 0.0% |
| `rule:context` | 200 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:router` | 200 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `validate:draft` | 183 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |

### Reliability & Routing Funnel

- **LLM-free fast-path:** `0/200` (`0.0%`)
- **Error / Timeout / Budget exceeded / Tool error:** `0.0%` / `0.0%` / `0.0%` / `—`
- **Run status:** `{'handoff_suggested': 197, 'completed': 3}` | **Skip reasons:** `{}`
- **Autopilot funnel:** `{'none': 200}` | **Handoff ticket rate:** `0.0%`

## 4. Chi phí & tài nguyên (Cost & Resource efficiency)

| Chỉ số | Giá trị |
|---|---|
| Total cost | `$0.098910` (`98,910` µUSD) |
| Avg / p95 cost per task | `494.6` / `817.0` µUSD |
| Cost per completed run | `494.6` µUSD |
| Tokens (in / out / cache_read / cache_write) | `688,642` / `48,617` / `556,160` / `0` |
| Avg tokens per LLM run | `3686.3` |
| Prompt cache hit rate | **`44.7%`** |
| Model calls (total / avg per LLM run / max) | `383` / `1.92` / `2` |
| Tool calls (total / avg per task / max) | `0` / `0.0` / `0` |
| Models served | `{'anthropic:claude-haiku-5-5': 383}` |

## Breakdown by Locale

| Locale | Tasks | `needs_human` | p50 (ms) | p95 (ms) | Avg Cost (µUSD) | Cache Hit | LLM-free | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `en` | 126 | 99.2% | 12737.1 | 19964.9 | 476.4 | 48.2% | 0.0% | 0.0% |
| `vi` | 74 | 97.3% | 14601.1 | 21831.5 | 525.5 | 38.5% | 0.0% | 0.0% |

## SLA Gate: FAILED

- system_ops.total.p95_ms: 21312.80 > SLA max 8000.00
