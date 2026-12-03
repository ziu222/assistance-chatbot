# 04 — Running AI Evaluations & Regression Gates

See [docs/evals/README.md](../evals/README.md) for the complete catalog of datasets and benchmark reports.

## 1. Fast CI Regression Gate (`--fake`, `$0`)

Used in `.github/workflows/ci.yml` on every PR to verify the entire eval pipeline, scoring logic, and baseline contract without calling external LLMs:

```bash
cd backend
uv run python evals/run_eval.py \
  --fake \
  --per-category 2 \
  --baseline evals/baseline.json \
  --max-drop 0.0
```

## 2. Live LLM Evaluation with Statistical Rigor

Run against real Claude / OpenAI routes with Wilson 95% confidence intervals, multi-run repeats, and category/shop filters:

```bash
cd backend
# Focused weak-group evaluation (2 repeats, raw output saved)
uv run python evals/run_eval.py \
  --categories after_hours,paused,injection \
  --repeats 2 \
  --raw evals/results/run_a.json
```

## 3. Paired Statistical Comparison (McNemar Test)

Compare two runs on the exact same task set to confirm whether a prompt/code change produced a statistically significant improvement:

```bash
cd backend
uv run python evals/compare_runs.py evals/results/run_a.json evals/results/run_b.json
```

## 4. Specialized Eval Suites

```bash
# Calibrated LLM Judge against 32 golden (draft, human_reply) pairs
uv run python evals/run_judge_eval.py

# Brand voice authoring assistant (8 cases)
uv run python evals/run_brand_voice_eval.py

# 3-line handoff ticket summary (12 cases)
uv run python evals/run_handoff_summary_eval.py
```
