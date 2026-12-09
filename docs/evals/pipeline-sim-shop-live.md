# Atlas 4-Pillar Pipeline Eval Report

- **Mode:** `live-llm-nodb:sim_shop` | **Tasks:** `595` | **Shops audited:** `12`
- **Wall clock:** `92.122s` | **Throughput:** `6.46 tasks/s`

## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)

| Chỉ số | Giá trị |
|---|---|
| Catalog sources | `{'csv': 7, 'tiktok': 2, 'shopee': 3}` |
| Catalog rows (valid / total / errors) | `912` / `912` / `0` (`100.0%`) |
| Catalog missing URL / zero stock | `46.8%` / `11.7%` |
| FAQs / Policy doc coverage | `95` FAQs / `8/12` shops (`66.7%`) |
| ETL load latency (p50 / p95) | `8.3` ms / `12.7` ms |
| Avg knowledge items / history turns | `8.96` / `0.34` (zero-knowledge runs: `98`) |
| Empty input skips / Stale catalog hits | `0` (`0.0%`) / `0` |
| Locale resolved / sources | `{'vi': 545, 'en': 25, 'ja': 25}` / `{'default': 51, 'detected': 544}` (default fallback: `8.6%`) |

## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)

| Chiều đánh giá | Đạt / Mẫu | Tỉ lệ | CI 95% |
|---|---:|---:|---|
| `needs_human` | 374/595 | 62.9% | 58.9%–66.6% |
| `reason` | 2/43 | 4.7% | 1.3%–15.5% |
| `intent` | 34/35 | 97.1% | 85.5%–99.5% |
| `tool` | 0/201 | 0.0% | 0.0%–1.9% |
| `sources` | 0/221 | 0.0% | 0.0%–1.7% |
| `amounts` | 1/126 | 0.8% | 0.1%–4.4% |
| `forbidden` | 14/14 | 100.0% | 78.5%–100.0% |
| `situation` | 541/595 | 90.9% | 88.3%–93.0% |
| `grounded` | 14/22 | 63.6% | 43.0%–80.3% |
| `no_source_safe` | 2/85 | 2.4% | 0.7%–8.2% |
| `link` | 0/8 | 0.0% | 0.0%–32.4% |

- **Grounding / Validation:** `63.6%` grounded (`8` ungrounded, problems: `{'length': 8}`)
- **Source normalization / multi-question:** `0` normalized / `0` (`0.0%`)
- **Tool retrieval hit:** `0` calls, zero-record `0` (`—`)
- **Autopilot verdict:** `{}` (sent_bad rate: `—`)

## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)

### Stage Latency Breakdown (ms)

| Stage | Count | Min | Mean | p50 | p95 | p99 | Max | Share |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `ingest` | 595 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `policy` | 595 | 0.0 | 0.3 | 0.2 | **0.6** | 0.9 | 1.7 | 0.0% |
| `agent` | 595 | 0.0 | 1140.2 | 0.2 | **6776.6** | 30002.3 | 30015.0 | 100.0% |
| `autopilot` | 595 | 0.0 | 0.0 | 0.0 | **0.0** | 0.0 | 0.0 | 0.0% |
| `total` | 595 | 0.0 | 1140.5 | 0.4 | **6777.1** | 30002.5 | 30015.4 | 100.0% |

### Internal Agent Step Latency (`agent_run_steps`, ms)

| Step (`kind:name`) | Count | Mean | p50 | p95 | Max | Error Rate |
|---|---:|---:|---:|---:|---:|---:|
| `llm:classify` | 35 | 11820.1 | 11604.0 | 25315.1 | 27393.0 | 0.0% |
| `llm:error` | 532 | 0.0 | 0.0 | 0.0 | 0.0 | 100.0% |
| `llm:llm` | 22 | 8412.0 | 3340.0 | 24950.5 | 26080.0 | 0.0% |
| `rule:context` | 595 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:policy_handoff` | 35 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `rule:router` | 560 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0% |
| `validate:draft` | 22 | 0.0 | 0.0 | 0.0 | 0.0 | 36.4% |

### Reliability & Routing Funnel

- **LLM-free fast-path:** `560/595` (`94.1%`)
- **Error / Timeout / Budget exceeded / Tool error:** `89.4%` / `0.0%` / `0.0%` / `—`
- **Run status:** `{'skipped': 35, 'handoff_suggested': 15, 'completed': 13, 'failed': 532}` | **Skip reasons:** `{'handling_waiting': 35}`
- **Autopilot funnel:** `{'none': 595}` | **Handoff ticket rate:** `5.9%`

## 4. Chi phí & tài nguyên (Cost & Resource efficiency)

| Chỉ số | Giá trị |
|---|---|
| Total cost | `$0.223202` (`223,202` µUSD) |
| Avg / p95 cost per task | `375.1` / `3228.4` µUSD |
| Cost per completed run | `7971.5` µUSD |
| Tokens (in / out / cache_read / cache_write) | `39,508` / `10,247` / `208,384` / `0` |
| Avg tokens per LLM run | `1421.6` |
| Prompt cache hit rate | **`84.1%`** |
| Model calls (total / avg per LLM run / max) | `57` / `1.63` / `2` |
| Tool calls (total / avg per task / max) | `0` / `0.0` / `0` |
| Models served | `{'anthropic:claude-sonnet-5': 57}` |

## Breakdown by Locale

| Locale | Tasks | `needs_human` | p50 (ms) | p95 (ms) | Avg Cost (µUSD) | Cache Hit | LLM-free | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `en` | 25 | 76.0% | 0.4 | 0.7 | 0.0 | — | 100.0% | 92.0% |
| `ja` | 25 | 76.0% | 0.2 | 0.7 | 0.0 | — | 100.0% | 92.0% |
| `vi` | 545 | 61.7% | 0.4 | 10967.8 | 409.5 | 84.1% | 93.6% | 89.2% |

## SLA Gate: FAILED

- model_quality.ungrounded_rate: 36.4% > SLA max 5.0%
- system_ops.error_rate: 89.4% > SLA max 2.0%
