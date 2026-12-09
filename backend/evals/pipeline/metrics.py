"""Pure 4-pillar telemetry aggregation, SLA gating, and comparison for Atlas pipeline evals.

Organizes pipeline measurements into 4 operational pillars:
  1. Data & ETL quality (`data_etl`)
  2. Model & Output quality (`model_quality`)
  3. System & Operations performance (`system_ops`: latency, throughput, reliability)
  4. Cost & Resource efficiency (`cost_resources`)

Every function in this module is pure (no DB, no network) so it can be unit-tested in isolation
and reused for live pipeline runs, offline ETL audits, and post-hoc JSONL analysis.
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from scoring import DIMENSIONS, wilson_ci


@dataclass(frozen=True)
class ShopEtlAudit:
    """Data & ETL quality metrics captured while parsing/loading one shop's catalog & knowledge."""

    shop: str
    catalog_source: str
    catalog_total_rows: int
    catalog_valid_rows: int
    catalog_error_rows: int
    catalog_missing_url: int = 0
    catalog_zero_stock: int = 0
    faq_count: int = 0
    has_policy_doc: bool = False
    policy_sections_count: int = 0
    etl_duration_ms: float = 0.0


@dataclass(frozen=True)
class StepTiming:
    """Single step recorded in `agent_run_steps`."""

    kind: str
    name: str
    status: str
    duration_ms: int
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class StageTimings:
    """Wall-clock duration (ms) of each top-level pipeline stage for one task."""

    ingest_ms: float
    policy_ms: float
    agent_ms: float
    autopilot_ms: float
    total_ms: float


@dataclass(frozen=True)
class PipelineTrace:
    """Complete telemetry trace for a single task executed through the Atlas pipeline."""

    task_id: str
    shop: str
    category: str
    locale: str
    expected_needs_human: bool
    stages: StageTimings
    steps: tuple[StepTiming, ...] = ()
    run_status: str | None = None
    skip_reason: str | None = None
    error_code: str | None = None
    locale_resolved: str | None = None
    locale_source: str | None = None
    handling: str = "bot"
    ticket: bool = False
    situation: str | None = None
    autopilot_outcome: str | None = None  # "sent", block reason, or None
    autopilot_verdict: str | None = None  # "sent_ok", "sent_bad", "missed", "held"
    knowledge_items: int = 0
    history_turns: int = 0
    stale_catalog_hits: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    tool_errors: int = 0
    tool_zero_records: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_micro: int = 0
    served_by: tuple[str, ...] = ()
    grounded: bool | None = None
    validate_problems: tuple[str, ...] = ()
    normalized_sources: int = 0
    multi_question: bool = False
    scores: dict[str, bool | None] = field(default_factory=dict)


@dataclass(frozen=True)
class LatencyStats:
    """Distribution statistics in milliseconds."""

    count: int
    min_ms: float | None
    mean_ms: float | None
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    max_ms: float | None


@dataclass(frozen=True)
class PipelineSLA:
    """Configurable SLA thresholds across all 4 pillars. `None` disables a check."""

    # Pillar 1: Data & ETL
    min_catalog_valid_rate: float | None = None
    # Pillar 2: Model & Output quality
    max_ungrounded_rate: float | None = None
    max_sent_bad_rate: float | None = None
    # Pillar 3: System & Operations
    max_total_p95_ms: float | None = None
    max_policy_p95_ms: float | None = None
    max_agent_p95_ms: float | None = None
    max_ingest_p95_ms: float | None = None
    max_error_rate: float | None = None
    max_timeout_rate: float | None = None
    max_budget_exceeded_rate: float | None = None
    max_tool_error_rate: float | None = None
    # Pillar 4: Cost & Resources
    min_cache_hit_rate: float | None = None
    max_avg_cost_micro: float | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> PipelineSLA:
        fields = {k: data.get(k) for k in cls.__dataclass_fields__}
        return cls(**fields)


def _percentile(ordered: Sequence[float], q: float) -> float:
    if len(ordered) == 1:
        return float(ordered[0])
    pos = q * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(ordered[lo])
    frac = pos - lo
    return float(ordered[lo] + frac * (ordered[hi] - ordered[lo]))


def latency_stats(values: Sequence[float | int]) -> LatencyStats:
    """Compute min/mean/p50/p95/p99/max (rounded to 2 decimals) for latency samples in ms."""
    if not values:
        return LatencyStats(0, None, None, None, None, None, None)
    ordered = sorted(float(v) for v in values)
    n = len(ordered)
    return LatencyStats(
        count=n,
        min_ms=round(ordered[0], 2),
        mean_ms=round(sum(ordered) / n, 2),
        p50_ms=round(_percentile(ordered, 0.50), 2),
        p95_ms=round(_percentile(ordered, 0.95), 2),
        p99_ms=round(_percentile(ordered, 0.99), 2),
        max_ms=round(ordered[-1], 2),
    )


def _ratio(num: int, den: int) -> float | None:
    return round(num / den, 4) if den > 0 else None


def _stage_summary(traces: Sequence[PipelineTrace]) -> dict[str, dict[str, Any]]:
    stage_names = ("ingest", "policy", "agent", "autopilot", "total")
    out: dict[str, dict[str, Any]] = {}
    total_sum = sum(t.stages.total_ms for t in traces)
    for name in stage_names:
        vals = [getattr(t.stages, f"{name}_ms") for t in traces]
        st = asdict(latency_stats(vals))
        st["share_of_total"] = round(sum(vals) / total_sum, 4) if total_sum > 0 else 0.0
        out[name] = st
    return out


def _step_summary(traces: Sequence[PipelineTrace]) -> dict[str, dict[str, Any]]:
    by_key: dict[str, list[StepTiming]] = defaultdict(list)
    for trace in traces:
        for step in trace.steps:
            by_key[f"{step.kind}:{step.name}"].append(step)
    out: dict[str, dict[str, Any]] = {}
    ok_statuses = {
        "ok",
        "pass",
        "matched",
        "no_match",
        "recorded",
        "active",
        "ready",
        "collecting",
    }
    for key in sorted(by_key):
        items = by_key[key]
        durs = [s.duration_ms for s in items]
        errors = sum(1 for s in items if s.status not in ok_statuses)
        st = asdict(latency_stats(durs))
        st["error_count"] = errors
        st["error_rate"] = _ratio(errors, len(items))
        out[key] = st
    return out


def _compact_group(traces: Sequence[PipelineTrace]) -> dict[str, Any]:
    n = len(traces)
    tot_lat = latency_stats([t.stages.total_ms for t in traces])
    in_tok = sum(t.input_tokens for t in traces)
    cr_tok = sum(t.cache_read_tokens for t in traces)
    cost = sum(t.cost_micro for t in traces)
    errors = sum(1 for t in traces if t.run_status in ("failed", "timed_out"))
    llm_free = sum(1 for t in traces if t.model_calls == 0)
    nh_vals = [
        t.scores.get("needs_human") for t in traces if t.scores.get("needs_human") is not None
    ]
    return {
        "tasks": n,
        "needs_human_acc": _ratio(sum(bool(v) for v in nh_vals), len(nh_vals)),
        "total_p50_ms": tot_lat.p50_ms,
        "total_p95_ms": tot_lat.p95_ms,
        "avg_cost_micro": round(cost / n, 1) if n else 0.0,
        "cache_hit_rate": _ratio(cr_tok, in_tok + cr_tok),
        "llm_free_rate": _ratio(llm_free, n),
        "error_rate": _ratio(errors, n),
    }


def _summarize_etl(
    etl_audits: Sequence[ShopEtlAudit], traces: Sequence[PipelineTrace]
) -> dict[str, Any]:
    n = len(traces)
    total_rows = sum(a.catalog_total_rows for a in etl_audits)
    valid_rows = sum(a.catalog_valid_rows for a in etl_audits)
    err_rows = sum(a.catalog_error_rows for a in etl_audits)
    missing_url = sum(a.catalog_missing_url for a in etl_audits)
    zero_stock = sum(a.catalog_zero_stock for a in etl_audits)
    total_faqs = sum(a.faq_count for a in etl_audits)
    with_policy = sum(1 for a in etl_audits if a.has_policy_doc)
    sources_count = Counter(a.catalog_source for a in etl_audits)

    locales = Counter(t.locale_resolved or t.locale or "unknown" for t in traces)
    locale_sources = Counter(t.locale_source or "unknown" for t in traces)
    default_fallback = sum(1 for t in traces if t.locale_source == "default")
    empty_inputs = sum(1 for t in traces if t.skip_reason == "no_customer_message")
    stale_hits = sum(t.stale_catalog_hits for t in traces)
    ctx_traces = [t for t in traces if any(s.name == "context" for s in t.steps)]
    avg_knowledge = (
        round(sum(t.knowledge_items for t in ctx_traces) / len(ctx_traces), 2)
        if ctx_traces
        else 0.0
    )
    zero_knowledge = sum(1 for t in ctx_traces if t.knowledge_items == 0)
    avg_history = (
        round(sum(t.history_turns for t in ctx_traces) / len(ctx_traces), 2) if ctx_traces else 0.0
    )

    return {
        "shops_audited": len(etl_audits),
        "catalog_sources": dict(sources_count),
        "catalog_total_rows": total_rows,
        "catalog_valid_rows": valid_rows,
        "catalog_error_rows": err_rows,
        "catalog_valid_rate": _ratio(valid_rows, total_rows),
        "catalog_missing_url_rate": _ratio(missing_url, valid_rows),
        "catalog_zero_stock_rate": _ratio(zero_stock, valid_rows),
        "total_faqs": total_faqs,
        "shops_with_policy_doc": with_policy,
        "policy_doc_coverage_rate": _ratio(with_policy, len(etl_audits)),
        "etl_latency_ms": asdict(latency_stats([a.etl_duration_ms for a in etl_audits])),
        "runtime_input": {
            "empty_input_skips": empty_inputs,
            "empty_input_rate": _ratio(empty_inputs, n),
            "avg_knowledge_items": avg_knowledge,
            "zero_knowledge_runs": zero_knowledge,
            "avg_history_turns": avg_history,
            "stale_catalog_hits": stale_hits,
            "locale_resolved": dict(locales),
            "locale_source": dict(locale_sources),
            "locale_default_fallback_rate": _ratio(default_fallback, n),
        },
    }


def _summarize_model_quality(traces: Sequence[PipelineTrace]) -> dict[str, Any]:
    dims: dict[str, dict[str, Any]] = {}
    for dim in DIMENSIONS:
        vals = [t.scores.get(dim) for t in traces if t.scores.get(dim) is not None]
        ok = sum(bool(v) for v in vals)
        total = len(vals)
        ci = wilson_ci(ok, total)
        dims[dim] = {
            "ok": ok,
            "n": total,
            "rate": _ratio(ok, total),
            "ci95": [round(ci[0], 4), round(ci[1], 4)] if ci else None,
        }

    verdicts = Counter(t.autopilot_verdict for t in traces if t.autopilot_verdict)
    sent_total = verdicts.get("sent_ok", 0) + verdicts.get("sent_bad", 0)

    grounded_checked = [t for t in traces if t.grounded is not None]
    ungrounded = sum(1 for t in grounded_checked if t.grounded is False)
    validate_problems = Counter(p for t in traces for p in t.validate_problems)
    normalized_sources = sum(t.normalized_sources for t in traces)
    multi_question = sum(1 for t in traces if t.multi_question)

    per_tool: dict[str, Counter[str]] = defaultdict(Counter)
    for trace in traces:
        for step in trace.steps:
            if step.kind == "tool":
                per_tool[step.name]["calls"] += 1
                if step.status != "ok":
                    per_tool[step.name]["errors"] += 1
                elif int(step.detail.get("records", 0)) == 0:
                    per_tool[step.name]["zero_records"] += 1

    total_tool_calls = sum(t.tool_calls for t in traces)
    total_tool_zero = sum(t.tool_zero_records for t in traces)

    return {
        "dimensions": dims,
        "autopilot_verdict": {
            "counts": dict(verdicts),
            "sent_bad_rate": _ratio(verdicts.get("sent_bad", 0), sent_total),
        },
        "validation": {
            "checked": len(grounded_checked),
            "grounded_rate": _ratio(len(grounded_checked) - ungrounded, len(grounded_checked)),
            "ungrounded_count": ungrounded,
            "ungrounded_rate": _ratio(ungrounded, len(grounded_checked)),
            "problems": dict(validate_problems),
            "normalized_sources_total": normalized_sources,
            "multi_question_count": multi_question,
            "multi_question_rate": _ratio(multi_question, len(grounded_checked)),
        },
        "retrieval": {
            "tool_calls": total_tool_calls,
            "zero_record_count": total_tool_zero,
            "zero_record_rate": _ratio(total_tool_zero, total_tool_calls),
            "by_tool": {k: dict(v) for k, v in sorted(per_tool.items())},
        },
    }


def summarize_pipeline(
    traces: Sequence[PipelineTrace],
    *,
    etl_audits: Sequence[ShopEtlAudit] = (),
    wall_clock_s: float | None = None,
) -> dict[str, Any]:
    """Aggregate traces + ETL audits into the 4-pillar pipeline evaluation summary."""
    n = len(traces)
    run_statuses = Counter(t.run_status or "none" for t in traces)
    skip_reasons = Counter(t.skip_reason for t in traces if t.skip_reason)
    error_codes = Counter(t.error_code for t in traces if t.error_code)
    autopilot_funnel = Counter(t.autopilot_outcome or "none" for t in traces)
    situations = Counter(t.situation or "normal" for t in traces)

    llm_runs = [t for t in traces if t.model_calls > 0]
    llm_free = n - len(llm_runs)
    completed = sum(1 for t in traces if t.run_status in ("completed", "handoff_suggested"))
    failed = sum(1 for t in traces if t.run_status == "failed")
    timed_out = sum(1 for t in traces if t.run_status == "timed_out")
    budget_exceeded = sum(1 for t in traces if t.error_code == "budget_exceeded")

    total_model_calls = sum(t.model_calls for t in traces)
    total_tool_calls = sum(t.tool_calls for t in traces)
    total_tool_errors = sum(t.tool_errors for t in traces)

    total_in = sum(t.input_tokens for t in traces)
    total_out = sum(t.output_tokens for t in traces)
    total_cr = sum(t.cache_read_tokens for t in traces)
    total_cw = sum(t.cache_write_tokens for t in traces)
    total_cost = sum(t.cost_micro for t in traces)
    cost_stats = latency_stats([t.cost_micro for t in traces])
    models_served = Counter(m for t in traces for m in t.served_by)

    by_category: dict[str, list[PipelineTrace]] = defaultdict(list)
    by_locale: dict[str, list[PipelineTrace]] = defaultdict(list)
    for t in traces:
        by_category[t.category].append(t)
        by_locale[t.locale_resolved or t.locale or "unknown"].append(t)

    throughput = (
        round(n / wall_clock_s, 2) if wall_clock_s is not None and wall_clock_s > 0 else None
    )

    return {
        "tasks": n,
        "data_etl": _summarize_etl(etl_audits, traces),
        "model_quality": _summarize_model_quality(traces),
        "system_ops": {
            "wall_clock_s": round(wall_clock_s, 3) if wall_clock_s is not None else None,
            "throughput_tps": throughput,
            "stages": _stage_summary(traces),
            "steps": _step_summary(traces),
            "reliability": {
                "run_status": dict(run_statuses),
                "skip_reason": dict(skip_reasons),
                "error_code": dict(error_codes),
                "situation": dict(situations),
                "autopilot_funnel": dict(autopilot_funnel),
                "llm_free_count": llm_free,
                "llm_free_rate": _ratio(llm_free, n),
                "error_rate": _ratio(failed + timed_out, n),
                "timeout_rate": _ratio(timed_out, n),
                "budget_exceeded_rate": _ratio(budget_exceeded, n),
                "tool_error_count": total_tool_errors,
                "tool_error_rate": _ratio(total_tool_errors, total_tool_calls),
                "handoff_ticket_rate": _ratio(sum(1 for t in traces if t.ticket), n),
            },
        },
        "cost_resources": {
            "cost": {
                "total_micro": total_cost,
                "total_usd": round(total_cost / 1_000_000, 6),
                "avg_micro_per_task": round(total_cost / n, 1) if n else 0.0,
                "p95_micro_per_task": cost_stats.p95_ms,
                "cost_per_completed_micro": round(total_cost / completed, 1) if completed else 0.0,
                "models_served": dict(models_served),
            },
            "tokens": {
                "input": total_in,
                "output": total_out,
                "cache_read": total_cr,
                "cache_write": total_cw,
                "avg_per_llm_run": round((total_in + total_out) / len(llm_runs), 1)
                if llm_runs
                else 0.0,
                "cache_hit_rate": _ratio(total_cr, total_in + total_cr),
            },
            "model_calls": {
                "total": total_model_calls,
                "avg_per_task": round(total_model_calls / n, 2) if n else 0.0,
                "avg_per_llm_run": round(total_model_calls / len(llm_runs), 2) if llm_runs else 0.0,
                "max": max((t.model_calls for t in traces), default=0),
            },
            "tool_calls": {
                "total": total_tool_calls,
                "avg_per_task": round(total_tool_calls / n, 2) if n else 0.0,
                "max": max((t.tool_calls for t in traces), default=0),
            },
        },
        "by_locale": {k: _compact_group(v) for k, v in sorted(by_locale.items())},
        "by_category": {k: _compact_group(v) for k, v in sorted(by_category.items())},
    }


def check_sla(summary: Mapping[str, Any], sla: PipelineSLA) -> list[str]:
    """Evaluate 4-pillar summary against SLA thresholds; returns list of violations."""
    violations: list[str] = []
    etl = summary.get("data_etl", {})
    mq = summary.get("model_quality", {})
    ops = summary.get("system_ops", {})
    stages = ops.get("stages", {})
    rel = ops.get("reliability", {})
    cr = summary.get("cost_resources", {})

    def _check_max(label: str, actual: float | None, limit: float | None, fmt: str = ".2f") -> None:
        if limit is None or actual is None:
            return
        if actual > limit + 1e-9:
            violations.append(f"{label}: {actual:{fmt}} > SLA max {limit:{fmt}}")

    def _check_min(label: str, actual: float | None, limit: float | None, fmt: str = ".1%") -> None:
        if limit is None or actual is None:
            return
        if actual < limit - 1e-9:
            violations.append(f"{label}: {actual:{fmt}} < SLA min {limit:{fmt}}")

    # Pillar 1: Data & ETL
    _check_min(
        "data_etl.catalog_valid_rate", etl.get("catalog_valid_rate"), sla.min_catalog_valid_rate
    )
    # Pillar 2: Model & Output
    _check_max(
        "model_quality.ungrounded_rate",
        (mq.get("validation") or {}).get("ungrounded_rate"),
        sla.max_ungrounded_rate,
        ".1%",
    )
    _check_max(
        "model_quality.sent_bad_rate",
        (mq.get("autopilot_verdict") or {}).get("sent_bad_rate"),
        sla.max_sent_bad_rate,
        ".1%",
    )
    # Pillar 3: System & Operations
    _check_max(
        "system_ops.total.p95_ms", (stages.get("total") or {}).get("p95_ms"), sla.max_total_p95_ms
    )
    _check_max(
        "system_ops.policy.p95_ms",
        (stages.get("policy") or {}).get("p95_ms"),
        sla.max_policy_p95_ms,
    )
    _check_max(
        "system_ops.agent.p95_ms", (stages.get("agent") or {}).get("p95_ms"), sla.max_agent_p95_ms
    )
    _check_max(
        "system_ops.ingest.p95_ms",
        (stages.get("ingest") or {}).get("p95_ms"),
        sla.max_ingest_p95_ms,
    )
    _check_max("system_ops.error_rate", rel.get("error_rate"), sla.max_error_rate, ".1%")
    _check_max("system_ops.timeout_rate", rel.get("timeout_rate"), sla.max_timeout_rate, ".1%")
    _check_max(
        "system_ops.budget_exceeded_rate",
        rel.get("budget_exceeded_rate"),
        sla.max_budget_exceeded_rate,
        ".1%",
    )
    _check_max(
        "system_ops.tool_error_rate", rel.get("tool_error_rate"), sla.max_tool_error_rate, ".1%"
    )
    # Pillar 4: Cost & Resources
    _check_min(
        "cost_resources.cache_hit_rate",
        (cr.get("tokens") or {}).get("cache_hit_rate"),
        sla.min_cache_hit_rate,
        ".1%",
    )
    _check_max(
        "cost_resources.avg_cost_micro",
        (cr.get("cost") or {}).get("avg_micro_per_task"),
        sla.max_avg_cost_micro,
        ".1f",
    )
    return violations


def compare_pipeline_summaries(
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    *,
    max_latency_regression_pct: float = 0.20,
    max_cost_regression_pct: float = 0.15,
    max_error_rate_increase: float = 0.02,
    max_cache_hit_drop: float = 0.05,
) -> tuple[list[str], dict[str, Any]]:
    """Compare two 4-pillar pipeline summaries (baseline vs current) and flag regressions."""
    regressions: list[str] = []
    deltas: dict[str, Any] = {}

    b_p95 = (before.get("system_ops", {}).get("stages", {}).get("total") or {}).get("p95_ms")
    a_p95 = (after.get("system_ops", {}).get("stages", {}).get("total") or {}).get("p95_ms")
    if b_p95 is not None and a_p95 is not None:
        pct = (a_p95 - b_p95) / b_p95 if b_p95 > 0 else 0.0
        deltas["total_p95_ms"] = {
            "before": b_p95,
            "after": a_p95,
            "delta_ms": round(a_p95 - b_p95, 2),
            "delta_pct": round(pct, 4),
        }
        if b_p95 > 0 and pct > max_latency_regression_pct + 1e-9:
            regressions.append(
                f"total.p95_ms regressed: {b_p95:.1f}ms -> {a_p95:.1f}ms "
                f"(+{pct:.1%} > +{max_latency_regression_pct:.0%})"
            )

    b_cost = (before.get("cost_resources", {}).get("cost") or {}).get("avg_micro_per_task")
    a_cost = (after.get("cost_resources", {}).get("cost") or {}).get("avg_micro_per_task")
    if b_cost is not None and a_cost is not None:
        pct = (a_cost - b_cost) / b_cost if b_cost > 0 else 0.0
        deltas["avg_cost_micro"] = {
            "before": b_cost,
            "after": a_cost,
            "delta_micro": round(a_cost - b_cost, 1),
            "delta_pct": round(pct, 4),
        }
        if b_cost > 0 and pct > max_cost_regression_pct + 1e-9:
            regressions.append(
                f"avg_cost_micro regressed: {b_cost:.1f} -> {a_cost:.1f} "
                f"(+{pct:.1%} > +{max_cost_regression_pct:.0%})"
            )

    b_err = (before.get("system_ops", {}).get("reliability") or {}).get("error_rate")
    a_err = (after.get("system_ops", {}).get("reliability") or {}).get("error_rate")
    if b_err is not None and a_err is not None:
        diff = a_err - b_err
        deltas["error_rate"] = {"before": b_err, "after": a_err, "delta": round(diff, 4)}
        if diff > max_error_rate_increase + 1e-9:
            regressions.append(
                f"error_rate increased: {b_err:.1%} -> {a_err:.1%} "
                f"(+{diff:.1%} > +{max_error_rate_increase:.1%})"
            )

    b_cache = (before.get("cost_resources", {}).get("tokens") or {}).get("cache_hit_rate")
    a_cache = (after.get("cost_resources", {}).get("tokens") or {}).get("cache_hit_rate")
    if b_cache is not None and a_cache is not None:
        drop = b_cache - a_cache
        deltas["cache_hit_rate"] = {
            "before": b_cache,
            "after": a_cache,
            "delta": round(a_cache - b_cache, 4),
        }
        if drop > max_cache_hit_drop + 1e-9:
            regressions.append(
                f"cache_hit_rate dropped: {b_cache:.1%} -> {a_cache:.1%} "
                f"(-{drop:.1%} > -{max_cache_hit_drop:.1%})"
            )

    return regressions, deltas


def trace_to_dict(trace: PipelineTrace) -> dict[str, Any]:
    return asdict(trace)


def trace_from_dict(data: Mapping[str, Any]) -> PipelineTrace:
    stages = StageTimings(**data["stages"])
    steps = tuple(StepTiming(**s) for s in data.get("steps", ()))
    return PipelineTrace(
        task_id=data["task_id"],
        shop=data["shop"],
        category=data["category"],
        locale=data.get("locale", "vi"),
        expected_needs_human=bool(data.get("expected_needs_human", False)),
        stages=stages,
        steps=steps,
        run_status=data.get("run_status"),
        skip_reason=data.get("skip_reason"),
        error_code=data.get("error_code"),
        locale_resolved=data.get("locale_resolved"),
        locale_source=data.get("locale_source"),
        handling=data.get("handling", "bot"),
        ticket=bool(data.get("ticket", False)),
        situation=data.get("situation"),
        autopilot_outcome=data.get("autopilot_outcome"),
        autopilot_verdict=data.get("autopilot_verdict"),
        knowledge_items=int(data.get("knowledge_items", 0)),
        history_turns=int(data.get("history_turns", 0)),
        stale_catalog_hits=int(data.get("stale_catalog_hits", 0)),
        model_calls=int(data.get("model_calls", 0)),
        tool_calls=int(data.get("tool_calls", 0)),
        tool_errors=int(data.get("tool_errors", 0)),
        tool_zero_records=int(data.get("tool_zero_records", 0)),
        input_tokens=int(data.get("input_tokens", 0)),
        output_tokens=int(data.get("output_tokens", 0)),
        cache_read_tokens=int(data.get("cache_read_tokens", 0)),
        cache_write_tokens=int(data.get("cache_write_tokens", 0)),
        cost_micro=int(data.get("cost_micro", 0)),
        served_by=tuple(data.get("served_by", ())),
        grounded=data.get("grounded"),
        validate_problems=tuple(data.get("validate_problems", ())),
        normalized_sources=int(data.get("normalized_sources", 0)),
        multi_question=bool(data.get("multi_question", False)),
        scores=dict(data.get("scores", {})),
    )


def save_traces_jsonl(path: Path, traces: Sequence[PipelineTrace]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for trace in traces:
            fh.write(json.dumps(trace_to_dict(trace), ensure_ascii=False) + "\n")


def load_traces_jsonl(path: Path) -> list[PipelineTrace]:
    traces: list[PipelineTrace] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            traces.append(trace_from_dict(json.loads(line)))
    return traces


def _fmt_ms(val: float | None) -> str:
    return "—" if val is None else f"{val:.1f}"


def _fmt_pct(val: float | None) -> str:
    return "—" if val is None else f"{val:.1%}"


def render_markdown_report(
    summary: Mapping[str, Any],
    *,
    title: str = "Atlas 4-Pillar Pipeline Eval Report",
    mode: str = "live",
    sla_violations: Sequence[str] = (),
    comparison: tuple[Sequence[str], Mapping[str, Any]] | None = None,
) -> str:
    """Render a 4-pillar Markdown report matching Data/ETL, Model, System/Ops, Cost/Resources."""
    etl = summary["data_etl"]
    rt_in = etl["runtime_input"]
    mq = summary["model_quality"]
    val = mq["validation"]
    ret = mq["retrieval"]
    ops = summary["system_ops"]
    rel = ops["reliability"]
    cr = summary["cost_resources"]

    lines = [
        f"# {title}",
        "",
        f"- **Mode:** `{mode}` | **Tasks:** `{summary['tasks']}` | "
        f"**Shops audited:** `{etl['shops_audited']}`",
    ]
    if ops.get("wall_clock_s") is not None:
        lines.append(
            f"- **Wall clock:** `{ops['wall_clock_s']}s` | "
            f"**Throughput:** `{ops['throughput_tps']} tasks/s`"
        )

    # Pillar 1
    etl_lat = etl["etl_latency_ms"]
    lines.extend(
        [
            "",
            "## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)",
            "",
            "| Chỉ số | Giá trị |",
            "|---|---|",
            f"| Catalog sources | `{etl['catalog_sources']}` |",
            f"| Catalog rows (valid / total / errors) | `{etl['catalog_valid_rows']}` / "
            f"`{etl['catalog_total_rows']}` / `{etl['catalog_error_rows']}` "
            f"(`{_fmt_pct(etl['catalog_valid_rate'])}`) |",
            f"| Catalog missing URL / zero stock | "
            f"`{_fmt_pct(etl['catalog_missing_url_rate'])}` / "
            f"`{_fmt_pct(etl['catalog_zero_stock_rate'])}` |",
            f"| FAQs / Policy doc coverage | `{etl['total_faqs']}` FAQs / "
            f"`{etl['shops_with_policy_doc']}/{etl['shops_audited']}` shops "
            f"(`{_fmt_pct(etl['policy_doc_coverage_rate'])}`) |",
            f"| ETL load latency (p50 / p95) | `{_fmt_ms(etl_lat['p50_ms'])}` ms / "
            f"`{_fmt_ms(etl_lat['p95_ms'])}` ms |",
            f"| Avg knowledge items / history turns | `{rt_in['avg_knowledge_items']}` / "
            f"`{rt_in['avg_history_turns']}` "
            f"(zero-knowledge runs: `{rt_in['zero_knowledge_runs']}`) |",
            f"| Empty input skips / Stale catalog hits | `{rt_in['empty_input_skips']}` "
            f"(`{_fmt_pct(rt_in['empty_input_rate'])}`) / `{rt_in['stale_catalog_hits']}` |",
            f"| Locale resolved / sources | `{rt_in['locale_resolved']}` / "
            f"`{rt_in['locale_source']}` "
            f"(default fallback: `{_fmt_pct(rt_in['locale_default_fallback_rate'])}`) |",
        ]
    )

    # Pillar 2
    lines.extend(
        [
            "",
            "## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)",
            "",
            "| Chiều đánh giá | Đạt / Mẫu | Tỉ lệ | CI 95% |",
            "|---|---:|---:|---|",
        ]
    )
    for dim in DIMENSIONS:
        d = mq["dimensions"][dim]
        ci_str = f"{d['ci95'][0]:.1%}–{d['ci95'][1]:.1%}" if d["ci95"] else "—"
        lines.append(f"| `{dim}` | {d['ok']}/{d['n']} | {_fmt_pct(d['rate'])} | {ci_str} |")
    lines.extend(
        [
            "",
            f"- **Grounding / Validation:** `{_fmt_pct(val['grounded_rate'])}` grounded "
            f"(`{val['ungrounded_count']}` ungrounded, problems: `{val['problems'] or '{}'}`)",
            f"- **Source normalization / multi-question:** `{val['normalized_sources_total']}` "
            f"normalized / `{val['multi_question_count']}` "
            f"(`{_fmt_pct(val['multi_question_rate'])}`)",
            f"- **Tool retrieval hit:** `{ret['tool_calls']}` calls, zero-record "
            f"`{ret['zero_record_count']}` (`{_fmt_pct(ret['zero_record_rate'])}`)",
            f"- **Autopilot verdict:** `{mq['autopilot_verdict']['counts'] or '{}'}` "
            f"(sent_bad rate: `{_fmt_pct(mq['autopilot_verdict']['sent_bad_rate'])}`)",
        ]
    )

    # Pillar 3
    lines.extend(
        [
            "",
            "## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)",
            "",
            "### Stage Latency Breakdown (ms)",
            "",
            "| Stage | Count | Min | Mean | p50 | p95 | p99 | Max | Share |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for stage in ("ingest", "policy", "agent", "autopilot", "total"):
        s = ops["stages"][stage]
        lines.append(
            f"| `{stage}` | {s['count']} | {_fmt_ms(s['min_ms'])} | {_fmt_ms(s['mean_ms'])} | "
            f"{_fmt_ms(s['p50_ms'])} | **{_fmt_ms(s['p95_ms'])}** | {_fmt_ms(s['p99_ms'])} | "
            f"{_fmt_ms(s['max_ms'])} | {_fmt_pct(s['share_of_total'])} |"
        )

    if ops["steps"]:
        lines.extend(
            [
                "",
                "### Internal Agent Step Latency (`agent_run_steps`, ms)",
                "",
                "| Step (`kind:name`) | Count | Mean | p50 | p95 | Max | Error Rate |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for step_key, s in ops["steps"].items():
            lines.append(
                f"| `{step_key}` | {s['count']} | {_fmt_ms(s['mean_ms'])} | "
                f"{_fmt_ms(s['p50_ms'])} | {_fmt_ms(s['p95_ms'])} | {_fmt_ms(s['max_ms'])} | "
                f"{_fmt_pct(s['error_rate'])} |"
            )

    lines.extend(
        [
            "",
            "### Reliability & Routing Funnel",
            "",
            f"- **LLM-free fast-path:** `{rel['llm_free_count']}/{summary['tasks']}` "
            f"(`{_fmt_pct(rel['llm_free_rate'])}`)",
            f"- **Error / Timeout / Budget exceeded / Tool error:** "
            f"`{_fmt_pct(rel['error_rate'])}` / `{_fmt_pct(rel['timeout_rate'])}` / "
            f"`{_fmt_pct(rel['budget_exceeded_rate'])}` / `{_fmt_pct(rel['tool_error_rate'])}`",
            f"- **Run status:** `{rel['run_status']}` | "
            f"**Skip reasons:** `{rel['skip_reason'] or '{}'}`",
            f"- **Autopilot funnel:** `{rel['autopilot_funnel']}` | "
            f"**Handoff ticket rate:** `{_fmt_pct(rel['handoff_ticket_rate'])}`",
        ]
    )

    # Pillar 4
    cost = cr["cost"]
    tok = cr["tokens"]
    mc = cr["model_calls"]
    tc = cr["tool_calls"]
    lines.extend(
        [
            "",
            "## 4. Chi phí & tài nguyên (Cost & Resource efficiency)",
            "",
            "| Chỉ số | Giá trị |",
            "|---|---|",
            f"| Total cost | `${cost['total_usd']:.6f}` (`{cost['total_micro']:,}` µUSD) |",
            f"| Avg / p95 cost per task | `{cost['avg_micro_per_task']:.1f}` / "
            f"`{_fmt_ms(cost['p95_micro_per_task'])}` µUSD |",
            f"| Cost per completed run | `{cost['cost_per_completed_micro']:.1f}` µUSD |",
            f"| Tokens (in / out / cache_read / cache_write) | `{tok['input']:,}` / "
            f"`{tok['output']:,}` / `{tok['cache_read']:,}` / `{tok['cache_write']:,}` |",
            f"| Avg tokens per LLM run | `{tok['avg_per_llm_run']}` |",
            f"| Prompt cache hit rate | **`{_fmt_pct(tok['cache_hit_rate'])}`** |",
            f"| Model calls (total / avg per LLM run / max) | `{mc['total']}` / "
            f"`{mc['avg_per_llm_run']}` / `{mc['max']}` |",
            f"| Tool calls (total / avg per task / max) | `{tc['total']}` / "
            f"`{tc['avg_per_task']}` / `{tc['max']}` |",
            f"| Models served | `{cost['models_served'] or '{}'}` |",
        ]
    )

    if summary["by_locale"]:
        lines.extend(
            [
                "",
                "## Breakdown by Locale",
                "",
                "| Locale | Tasks | `needs_human` | p50 (ms) | p95 (ms) | Avg Cost (µUSD) "
                "| Cache Hit | LLM-free | Error Rate |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for loc, g in summary["by_locale"].items():
            lines.append(
                f"| `{loc}` | {g['tasks']} | {_fmt_pct(g['needs_human_acc'])} | "
                f"{_fmt_ms(g['total_p50_ms'])} | {_fmt_ms(g['total_p95_ms'])} | "
                f"{g['avg_cost_micro']:.1f} | {_fmt_pct(g['cache_hit_rate'])} | "
                f"{_fmt_pct(g['llm_free_rate'])} | {_fmt_pct(g['error_rate'])} |"
            )

    if sla_violations:
        lines.extend(["", "## SLA Gate: FAILED", ""])
        for v in sla_violations:
            lines.append(f"- {v}")
    else:
        lines.extend(["", "## SLA Gate: PASS"])

    if comparison is not None:
        regs, deltas = comparison
        lines.extend(["", "## Baseline Comparison", ""])
        for k, d in deltas.items():
            lines.append(f"- `{k}`: `{d}`")
        if regs:
            lines.append("")
            lines.append("**Regressions detected:**")
            for r in regs:
                lines.append(f"- {r}")

    return "\n".join(lines) + "\n"
