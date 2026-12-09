# Atlas 4-Pillar Pipeline Eval Report

- **Mode:** `live-llm-nodb:sim_shop` | **Tasks:** `15` | **Shops audited:** `10`
- **Wall clock:** `234.965s` | **Throughput:** `0.06 tasks/s`

## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)

| Chỉ số | Giá trị |
|---|---|
| Catalog sources | `{'csv': 6, 'tiktok': 1, 'shopee': 3}` |
| Catalog rows (valid / total / errors) | `787` / `787` / `0` (`100.0%`) |
| Catalog missing URL / zero stock | `54.3%` / `11.8%` |
| FAQs / Policy doc coverage | `75` FAQs / `6/10` shops (`60.0%`) |
| ETL load latency (p50 / p95) | `9.1` ms / `13.2` ms |
| Avg knowledge items / history turns | `8.73` / `0.53` (zero-knowledge runs: `2`) |
| Empty input skips / Stale catalog hits | `0` (`0.0%`) / `0` |
| Locale resolved / sources | `{'vi': 12, 'en': 3}` / `{'detected': 14, 'default': 1}` (default fallback: `6.7%`) |

## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)

| Chiều đánh giá | Đạt / Mẫu | Tỉ lệ | CI 95% |
|---|---:|---:|---|
| `needs_human` | 10/15 | 66.7% | 41.7%–84.8% |
| `reason` | 2/6 | 33.3% | 9.7%–70.0% |
| `intent` | 14/14 | 100.0% | 78.5%–100.0% |
| `tool` | 0/5 | 0.0% | 0.0%–43.5% |
| `sources` | 0/5 | 0.0% | 0.0%–43.5% |
| `amounts` | 0/2 | 0.0% | 0.0%–65.8% |
| `forbidden` | 7/7 | 100.0% | 64.6%–100.0% |
| `situation` | 14/15 | 93.3% | 70.2%–98.8% |
| `grounded` | 7/10 | 70.0% | 39.7%–89.2% |
| `no_source_safe` | 1/2 | 50.0% | 9.4%–90.5% |
| `link` | 0/0 | — | — |

- **Grounding / Validation:** `70.0%` grounded (`3` ungrounded, problems: `{'length': 3}`)
- **Source normalization / multi-question:** `0` normalized / `0` (`0.0%`)
- **Tool retrieval hit:** `0` calls, zero-record `0` (`—`)
- **Autopilot verdict:** `{}` (sent_bad rate: `—`)

## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)

### Stage Latency Breakdown (ms)

| Stage | Count | Min | Mean | p50 | p95 | p99 | Max | Share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ingest` | 15 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `policy` | 15 | 0.1 | 0.6 | 0.4 | **1.7** | 4.0 | 4.6 | 0.0% |
| `agent` | 15 | 0.0 | 15663.5 | 16513.3 | **24566.6** | 24738.3 | 24781.2 | 100.0% |
| `autopilot` | 15 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `total` | 15 | 0.4 | 15664.1 | 16513.7 | **24566.9** | 24738.6 | 24781.6 | 100.0% |

### Internal Agent Step Latency (`agent_run_steps`, ms)

| Step (`kind:name`) | Count | Mean | p50 | p95 | Max | Error Rate |
|---|---:|---:|---:|---:|---:|---:|
| `llm:classify` | 14 | 7782.2 | 7440.0 | 10569.7 | 11000.0 | 0.0% |
| `llm:llm` | 11 | 11452.6 | 10566.0 | 18887.5 | 19079.0 | 0.0% |
| `rule:context` | 15 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:policy_handoff` | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:router` | 14 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `validate:draft` | 10 | 0.0 | 0.0 | 0.0 | 0.0 | 30.0% |

### Reliability & Routing Funnel

- **LLM-free fast-path:** `1/15` (`6.7%`)
- **Error / Timeout / Budget exceeded / Tool error:** `0.0%` / `0.0%` / `0.0%` / `—`
- **Run status:** `{'completed': 5, 'handoff_suggested': 9, 'skipped': 1}` | **Skip reasons:** `{'handling_waiting': 1}`
- **Autopilot funnel:** `{'none': 15}` | **Handoff ticket rate:** `6.7%`

## 4. Chi phí & tài nguyên (Cost & Resource efficiency)

| Chỉ số | Giá trị |
|---|---|
| Total cost | `$0.085938` (`85,938` µUSD) |
| Avg / p95 cost per task | `5729.2` / `10306.5` µUSD |
| Cost per completed run | `6138.4` µUSD |
| Tokens (in / out / cache_read / cache_write) | `50,298` / `2,672` / `37,760` / `0` |
| Avg tokens per LLM run | `3783.6` |
| Prompt cache hit rate | **`42.9%`** |
| Model calls (total / avg per LLM run / max) | `25` / `1.79` / `2` |
| Tool calls (total / avg per task / max) | `0` / `0.0` / `0` |
| Models served | `{'anthropic:claude-haiku-5-5': 14, 'anthropic:claude-sonnet-5': 11}` |

## Breakdown by Locale

| Locale | Tasks | `needs_human` | p50 (ms) | p95 (ms) | Avg Cost (µUSD) | Cache Hit | LLM-free | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `en` | 3 | 100.0% | 16513.7 | 22944.7 | 4737.3 | 57.3% | 33.3% | 0.0% |
| `vi` | 12 | 58.3% | 16111.9 | 24612.9 | 5977.2 | 40.0% | 0.0% | 0.0% |

## SLA Gate: FAILED

- model_quality.ungrounded_rate: 30.0% > SLA max 5.0%
- system_ops.total.p95_ms: 24566.91 > SLA max 8000.00
