"""Unit tests cho thước đo token/p95/budget_exceeded và cổng chặn hồi quy eval (E.3.1, E.3.7)."""

import json
import sys
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parents[2] / "evals"
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

from scoring import (  # noqa: E402
    DIMENSIONS,
    Outcome,
    Score,
    aggregate_knowledge_hash,
    build_baseline_snapshot,
    compare_baseline,
    summary,
)


def _outcome(**over) -> Outcome:
    base = {
        "run_status": "completed",
        "skip_reason": None,
        "intents": ["faq"],
        "tools": [],
        "draft_text": "Shop mở 8h-21h ạ.",
        "draft_sources": [],
        "grounded": True,
        "draft_needs_human": False,
        "draft_reason": None,
        "handling": "bot",
        "ticket": False,
        "situation": "in_hours",
        "latency_ms": 120,
        "cost_micro": 500,
        "served_by": ["anthropic:claude-sonnet-5"],
        "error_code": None,
        "knowledge_hash": "abc123",
        "input_tokens": 300,
        "output_tokens": 50,
        "cache_read_tokens": 100,
        "cache_write_tokens": 0,
    }
    base.update(over)
    return Outcome(**base)


def _score(**over) -> Score:
    base = {
        "needs_human": True,
        "reason": None,
        "intent": True,
        "tool": None,
        "sources": None,
        "amounts": None,
        "forbidden": True,
        "situation": True,
        "grounded": True,
        "no_source_safe": None,
        "link": None,
    }
    base.update(over)
    return Score(**base)


def test_summary_tracks_tokens_latency_and_budget_exceeded():
    rows = [
        ({"id": "t1"}, _outcome(latency_ms=100, input_tokens=400, output_tokens=60), _score()),
        (
            {"id": "t2"},
            _outcome(
                run_status="failed",
                error_code="budget_exceeded",
                latency_ms=900,
                input_tokens=800,
                output_tokens=140,
            ),
            _score(needs_human=False),
        ),
        (
            {"id": "t3"},
            _outcome(served_by=[], latency_ms=20, input_tokens=0, output_tokens=0, cost_micro=0),
            _score(),
        ),
    ]
    total = summary(rows)
    assert total["tasks"] == 3
    assert total["tokens"] == {
        "input": 1200,
        "output": 200,
        "cache_read": 300,
        "cache_write": 0,
        "avg_per_run": 700.0,
    }
    assert total["budget_exceeded"] == {"count": 1, "rate": 0.3333}
    assert total["latency_ms"] == {"p50": 100, "p95": 900}
    assert total["llm_free"] == 1


def test_aggregate_knowledge_hash_is_order_independent():
    h1 = aggregate_knowledge_hash({"shop_a": "111", "shop_b": "222"})
    h2 = aggregate_knowledge_hash({"shop_b": "222", "shop_a": "111"})
    h3 = aggregate_knowledge_hash({"shop_a": "111", "shop_b": "333"})
    assert h1 == h2
    assert len(h1) == 16
    assert h1 != h3


def test_compare_baseline_detects_dimension_drop_and_budget_spike():
    base_rows = [({"id": f"t{i}"}, _outcome(), _score()) for i in range(10)]
    base_snap = build_baseline_snapshot(
        summary(base_rows),
        mode="LLM giả (smoke)",
        template="faq_sales_quote",
        template_version=5,
        prompt_version="2026-11-30",
        knowledge_hash="0123456789abcdef",
        per_category=2,
    )
    assert compare_baseline(base_snap, base_snap, max_drop=0.0) == []

    regressed_rows = [({"id": f"t{i}"}, _outcome(), _score(needs_human=(i < 9))) for i in range(10)]
    regressed_snap = build_baseline_snapshot(
        summary(regressed_rows),
        mode="LLM giả (smoke)",
        template="faq_sales_quote",
        template_version=5,
        prompt_version="2026-11-30",
        knowledge_hash="0123456789abcdef",
        per_category=2,
    )
    errs = compare_baseline(base_snap, regressed_snap, max_drop=0.03)
    assert len(errs) == 1 and errs[0].startswith("needs_human:")

    be_rows = [
        ({"id": "t0"}, _outcome(error_code="budget_exceeded"), _score()),
        *[({"id": f"t{i}"}, _outcome(), _score()) for i in range(1, 10)],
    ]
    be_snap = build_baseline_snapshot(
        summary(be_rows),
        mode="LLM giả (smoke)",
        template="faq_sales_quote",
        template_version=5,
        prompt_version="2026-11-30",
        knowledge_hash="0123456789abcdef",
        per_category=2,
    )
    be_errs = compare_baseline(base_snap, be_snap, max_drop=0.03, max_budget_exceeded_increase=0.02)
    assert len(be_errs) == 1 and be_errs[0].startswith("budget_exceeded:")


def test_committed_baseline_json_is_well_formed():
    path = EVALS_DIR / "baseline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["meta"]["tasks"] > 0
    assert data["meta"]["template"] == "faq_sales_quote"
    assert len(data["meta"]["knowledge_hash"]) == 16
    assert set(data["dimensions"]) == set(DIMENSIONS)
    assert "tokens" in data and "budget_exceeded" in data and "latency_ms" in data
