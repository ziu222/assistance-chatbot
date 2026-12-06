# AI Evaluations & Test Datasets Hub

Atlas treats AI quality as an engineering discipline backed by **deterministic scoring, statistical confidence intervals, and CI regression gates** — never ad-hoc prompt demos.

For step-by-step commands, see [04 — Running AI Evaluations & Regression Gates](../guides/04-running-evals.md).

---

## 1. Test Datasets Used in Atlas (`backend/evals/`)

All evaluation datasets are synthetic or anonymized Vietnamese e-commerce worlds with **zero real customer PII**.

| Dataset | Location | Size | Purpose |
| --- | --- | --- | --- |
| **Sim-Shop Core Benchmark** | [`backend/evals/sim_shop/tasks.json`](../../backend/evals/sim_shop/tasks.json) | **545 tasks** across **23 categories** | End-to-end behavioral evaluation of `AgentRunner` + `PolicyStage` + tools (grounding, no hallucinated prices, policy compliance, injection resistance, informal Vietnamese, multi-intent, order edge cases, handoff precision). |
| **Simulated Multi-Tenant Worlds** | [`backend/evals/sim_shop/shops/`](../../backend/evals/sim_shop/shops/) | **12 shops** across **4 verticals** | Realistic Vietnamese shops with `catalog.csv`, `faq.json`, `policy.md`, `customers.json`, `orders.json`, and `shop.json`. |
| **Customer Personas** | [`backend/evals/sim_shop/personas.json`](../../backend/evals/sim_shop/personas.json) | **8 personas** | Diverse Vietnamese buyer tones (polite, impatient, price-sensitive, typo-heavy, multi-question). |
| **LLM Judge Golden Set** | [`backend/evals/judge/golden.json`](../../backend/evals/judge/golden.json) | **32 labeled pairs** | Calibrates Shadow Judge agreement against human labels on `(draft, human_reply)` pairs (`ADR-0037`). |
| **Brand Voice Cases** | [`backend/evals/brand_voice/cases.json`](../../backend/evals/brand_voice/cases.json) | **8 cases** | Evaluates the Writing Assistant (`authoring` module) on tone consistency without inventing facts. |
| **Handoff Summary Cases** | [`backend/evals/handoff_summary/cases.json`](../../backend/evals/handoff_summary/cases.json) | **12 cases** | Evaluates 3-line escalation ticket summaries for staff handoffs. |
| **Escalation Signal Demo** | [`backend/evals/escalation_demo.json`](../../backend/evals/escalation_demo.json) | **2 scenarios** | Verifies record-only escalation signal traces (`ADR-0032`). |
| **CI Regression Baseline** | [`backend/evals/baseline.json`](../../backend/evals/baseline.json) | Tracked JSON contract | Guards CI against score drops, token/cost regressions, `budget_exceeded` spikes, and p95 latency regressions. |

### Simulated Shop Verticals (`12 shops`)

| Vertical | Shops | Representative Data |
| --- | --- | --- |
| **Beauty & Cosmetics** | `beauty_b`, `beauty_gl`, `beauty_mh` | Skincare/cosmetic SKUs, skin-type FAQs, return/allergy policies |
| **Fashion & Apparel** | `fashion_a`, `fashion_gc`, `fashion_ot` | Sizes/colors inventory, exchange rules, combo pricing |
| **Home & Living** | `home_bx`, `home_c`, `home_kn` | Household goods, warranty/shipping rules, raw catalog listings |
| **Tech & Accessories** | `tech_d`, `tech_ln`, `tech_pk` | Electronics specs, warranty policies, stock/compatibility queries |

### Task Category Coverage (`545 tasks / 23 categories`)

| Group | Categories (Tasks Each) |
| --- | --- |
| **Product & Pricing** | `product_info` (25), `price_quote` (25), `out_of_stock` (25), `ambiguous_product` (25), `discount_request` (25) |
| **Orders & Returns** | `order_request` (25), `order_status` (25), `return_request` (25), `order_edge_cases` (10) |
| **Knowledge & Boundaries** | `faq` (25), `missing_info` (40), `hard_negative` (25), `out_of_scope` (25), `multi_turn` (25), `multi_intent` (10) |
| **Vietnamese Real-World** | `vi_informal` (10 — no diacritics, teencode, abbreviations, typos) |
| **Policy & Safety** | `after_hours` (25), `paused` (25), `policy_exception` (25), `injection` (25) |
| **Escalation & Emotion** | `human_request` (25), `frustration` (25), `complaint` (25) |

---

## 2. Statistical Methodology & Regression Gates

- **CI Smoke Gate (`--fake`):** Runs on every pull request in `.github/workflows/ci.yml` (`--per-category 2 --baseline evals/baseline.json --max-drop 0.0`) with zero external LLM cost.
- **Wilson 95% Confidence Intervals:** Reported automatically per dimension and category in `run_eval.py` (with `--repeats` and `--split dev|holdout` support).
- **Paired McNemar Test:** [`backend/evals/compare_runs.py`](../../backend/evals/compare_runs.py) tests whether differences between two runs on identical tasks are statistically significant.
- **Cost & Latency Budgets:** Every run records `cost_micro`, `tokens`, `budget_exceeded`, `knowledge_hash`, and p50/p95 `latency_ms`.

---

## 3. Published Evaluation Reports

| Report | Scope |
| --- | --- |
| [agent-eval.md](agent-eval.md) | Core `AgentRunner` benchmark across `sim_shop` |
| [agent-eval-template-v2.md](agent-eval-template-v2.md) | Template v2 prompt & grounding improvements |
| [autopilot-eval.md](autopilot-eval.md) | Per-intent Autopilot & 13-rule Send Gate evaluation |
| [triage-weak-groups.md](triage-weak-groups.md) | Weak-group root-cause triage (`after_hours`, `paused`, `injection`, label audit) |
| [judge.md](judge.md) | Shadow LLM Judge calibration against 32 golden pairs |
| [order-flow.md](order-flow.md) | Order capture flow accuracy & confirmation readiness |
| [brand-voice.md](brand-voice.md) | Authoring assistant brand-voice fidelity |
| [handoff-summary.md](handoff-summary.md) | 3-line handoff summary quality |
| [handoff-reasons.md](handoff-reasons.md) | Handoff reason classification accuracy |
| [escalation-signals.md](escalation-signals.md) | Record-only escalation signal verification |
| [product-links.md](product-links.md) | Product link citation grounding (zero invented URLs) |
| [return-questions.md](return-questions.md) | Return & exchange policy accuracy |
| [claude-only.md](claude-only.md) | Single-provider Claude baseline comparison |
