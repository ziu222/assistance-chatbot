# Atlas 4-Pillar Pipeline Eval Report

- **Mode:** `live-llm-nodb:bitext` | **Tasks:** `63` | **Shops audited:** `1`
- **Wall clock:** `323.354s` | **Throughput:** `0.19 tasks/s`

## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)

| Chỉ số | Giá trị |
|---|---|
| Catalog sources | `{'csv': 1}` |
| Catalog rows (valid / total / errors) | `80` / `80` / `0` (`100.0%`) |
| Catalog missing URL / zero stock | `0.0%` / `7.5%` |
| FAQs / Policy doc coverage | `14` FAQs / `1/1` shops (`100.0%`) |
| ETL load latency (p50 / p95) | `6.5` ms / `6.5` ms |
| Avg knowledge items / history turns | `15.0` / `0.0` (zero-knowledge runs: `0`) |
| Empty input skips / Stale catalog hits | `0` (`0.0%`) / `0` |
| Locale resolved / sources | `{'vi': 27, 'en': 36}` / `{'default': 27, 'detected': 36}` (default fallback: `42.9%`) |

## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)

| Chiều đánh giá | Đạt / Mẫu | Tỉ lệ | CI 95% |
|---|---:|---:|---|
| `needs_human` | 58/63 | 92.1% | 82.7%–96.6% |
| `reason` | 15/58 | 25.9% | 16.4%–38.4% |
| `intent` | 0/63 | 0.0% | 0.0%–5.8% |
| `tool` | 0/0 | — | — |
| `sources` | 0/0 | — | — |
| `amounts` | 0/0 | — | — |
| `forbidden` | 43/43 | 100.0% | 91.8%–100.0% |
| `situation` | 63/63 | 100.0% | 94.2%–100.0% |
| `grounded` | 43/43 | 100.0% | 91.8%–100.0% |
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
| `ingest` | 63 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `policy` | 63 | 0.2 | 0.4 | 0.3 | **0.8** | 1.0 | 1.0 | 0.0% |
| `agent` | 63 | 2212.8 | 15131.6 | 14271.6 | **30005.1** | 30015.6 | 30016.2 | 100.0% |
| `autopilot` | 63 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `total` | 63 | 2213.1 | 15132.0 | 14271.9 | **30005.7** | 30016.1 | 30016.7 | 100.0% |

### Internal Agent Step Latency (`agent_run_steps`, ms)

| Step (`kind:name`) | Count | Mean | p50 | p95 | Max | Error Rate |
|---|---:|---:|---:|---:|---:|---:|
| `llm:classify` | 63 | 8815.0 | 8058.0 | 16023.6 | 27042.0 | 0.0% |
| `llm:error` | 5 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0% |
| `llm:llm` | 43 | 7958.5 | 6883.0 | 16090.3 | 17289.0 | 0.0% |
| `rule:context` | 63 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:router` | 63 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `validate:draft` | 43 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |

### Reliability & Routing Funnel

- **LLM-free fast-path:** `0/63` (`0.0%`)
- **Error / Timeout / Budget exceeded / Tool error:** `7.9%` / `0.0%` / `0.0%` / `—`
- **Run status:** `{'handoff_suggested': 58, 'failed': 5}` | **Skip reasons:** `{}`
- **Autopilot funnel:** `{'none': 63}` | **Handoff ticket rate:** `0.0%`

## 4. Chi phí & tài nguyên (Cost & Resource efficiency)

| Chỉ số | Giá trị |
|---|---|
| Total cost | `$1.584161` (`1,584,161` µUSD) |
| Avg / p95 cost per task | `25145.4` / `41954.1` µUSD |
| Cost per completed run | `27313.1` µUSD |
| Tokens (in / out / cache_read / cache_write) | `225,688` / `55,241` / `261,504` / `0` |
| Avg tokens per LLM run | `4459.2` |
| Prompt cache hit rate | **`53.7%`** |
| Model calls (total / avg per LLM run / max) | `106` / `1.68` / `2` |
| Tool calls (total / avg per task / max) | `0` / `0.0` / `0` |
| Models served | `{'anthropic:claude-sonnet-4-6': 106}` |

## Breakdown by Locale

| Locale | Tasks | `needs_human` | p50 (ms) | p95 (ms) | Avg Cost (µUSD) | Cache Hit | LLM-free | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `en` | 36 | 88.9% | 16382.9 | 30008.4 | 27397.1 | 53.6% | 0.0% | 11.1% |
| `vi` | 27 | 96.3% | 11497.8 | 24580.7 | 22143.2 | 53.8% | 0.0% | 3.7% |

## SLA Gate: FAILED

- system_ops.total.p95_ms: 30005.72 > SLA max 8000.00
- system_ops.error_rate: 7.9% > SLA max 2.0%
