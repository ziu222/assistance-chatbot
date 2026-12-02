"""Unit tests cho Wilson CI, kiểm định McNemar theo cặp và tách dev/holdout (E.3.2, E.3.3)."""

import json
import sys
from pathlib import Path

import pytest

EVALS_DIR = Path(__file__).resolve().parents[2] / "evals"
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

from compare_runs import render_comparison  # noqa: E402
from scoring import (  # noqa: E402
    filter_tasks_by_split,
    mcnemar_compare,
    mcnemar_exact_p,
    partition_tasks,
    wilson_ci,
)


def test_wilson_ci_bounds_and_edge_cases():
    assert wilson_ci(0, 0) is None
    lo, hi = wilson_ci(20, 25)
    assert 0.60 < lo < 0.62 and 0.90 < hi < 0.92
    lo0, hi0 = wilson_ci(0, 25)
    assert lo0 == pytest.approx(0.0, abs=1e-12) and 0.10 < hi0 < 0.15
    lo1, hi1 = wilson_ci(25, 25)
    assert 0.85 < lo1 < 0.90 and hi1 == pytest.approx(1.0, abs=1e-12)


def test_mcnemar_exact_p_and_paired_comparison():
    assert mcnemar_exact_p(0, 0) == 1.0
    assert mcnemar_exact_p(5, 5) == 1.0
    # 10 improved vs 0 regressed -> exact p = 2 * (0.5 ** 10) = 0.001953125
    assert mcnemar_exact_p(10, 0) == pytest.approx(2 * (0.5**10))
    # Large discordant count uses chi-square fallback smoothly
    assert mcnemar_exact_p(150, 80) < 0.001

    run_a = {f"t{i}": {"needs_human": i < 2, "amounts": None, "situation": True} for i in range(12)}
    run_b = {f"t{i}": {"needs_human": True, "amounts": None, "situation": True} for i in range(12)}
    cmp = mcnemar_compare(run_a, run_b)
    assert cmp["needs_human"]["paired"] == 12
    assert cmp["needs_human"]["a_ok"] == 2
    assert cmp["needs_human"]["b_ok"] == 12
    assert cmp["needs_human"]["improved"] == 10
    assert cmp["needs_human"]["regressed"] == 0
    assert cmp["needs_human"]["p_value"] < 0.01
    assert cmp["amounts"]["paired"] == 0

    md = render_comparison("before.jsonl", "after.jsonl", run_a, run_b)
    assert "So sánh theo cặp" in md
    assert "| needs_human | 12 |" in md


def test_partition_tasks_is_deterministic_stratified_and_disjoint():
    tasks = json.loads((EVALS_DIR / "sim_shop" / "tasks.json").read_text(encoding="utf-8"))
    m1 = partition_tasks(tasks, holdout_ratio=0.25)
    m2 = partition_tasks(list(reversed(tasks)), holdout_ratio=0.25)
    assert m1 == m2  # không phụ thuộc thứ tự input

    dev = filter_tasks_by_split(tasks, "dev", holdout_ratio=0.25)
    holdout = filter_tasks_by_split(tasks, "holdout", holdout_ratio=0.25)
    assert len(dev) + len(holdout) == len(tasks)
    assert set(t["id"] for t in dev).isdisjoint(t["id"] for t in holdout)
    ratio = len(holdout) / len(tasks)
    assert 0.20 <= ratio <= 0.30

    # Mỗi nhóm nhiệm vụ trong sim_shop đều có mặt trong cả dev và holdout.
    dev_cats = {t["category"] for t in dev}
    holdout_cats = {t["category"] for t in holdout}
    all_cats = {t["category"] for t in tasks}
    assert dev_cats == all_cats
    assert holdout_cats == all_cats

    with pytest.raises(ValueError, match="unknown split"):
        filter_tasks_by_split(tasks, "invalid")
