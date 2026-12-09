"""Unit tests for the 4-Pillar Atlas Pipeline Eval Suite."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evals"))

import run_pipeline_eval  # noqa: E402
from pipeline.metrics import (  # noqa: E402
    PipelineSLA,
    PipelineTrace,
    ShopEtlAudit,
    StageTimings,
    StepTiming,
    check_sla,
    compare_pipeline_summaries,
    latency_stats,
    load_traces_jsonl,
    render_markdown_report,
    save_traces_jsonl,
    summarize_pipeline,
)


def _sample_etl_audits() -> list[ShopEtlAudit]:
    return [
        ShopEtlAudit(
            shop="fashion_a",
            catalog_source="csv",
            catalog_total_rows=50,
            catalog_valid_rows=48,
            catalog_error_rows=2,
            catalog_missing_url=5,
            catalog_zero_stock=4,
            faq_count=12,
            has_policy_doc=True,
            policy_sections_count=8,
            etl_duration_ms=14.5,
        ),
        ShopEtlAudit(
            shop="tech_d",
            catalog_source="shopee",
            catalog_total_rows=50,
            catalog_valid_rows=50,
            catalog_error_rows=0,
            catalog_missing_url=0,
            catalog_zero_stock=6,
            faq_count=8,
            has_policy_doc=False,
            policy_sections_count=0,
            etl_duration_ms=22.0,
        ),
    ]


def _sample_traces() -> list[PipelineTrace]:
    return [
        PipelineTrace(
            task_id="t-1",
            shop="fashion_a",
            category="price_quote",
            locale="vi",
            expected_needs_human=False,
            stages=StageTimings(
                ingest_ms=12.0,
                policy_ms=18.0,
                agent_ms=620.0,
                autopilot_ms=15.0,
                total_ms=665.0,
            ),
            steps=(
                StepTiming("rule", "gate", "pass", 2),
                StepTiming("rule", "context", "ok", 10, {"knowledge_items": 6, "history": 2}),
                StepTiming("llm", "classify", "ok", 180),
                StepTiming("tool", "search_products", "ok", 25, {"records": 3}),
                StepTiming("llm", "llm", "ok", 390),
                StepTiming("validate", "draft", "ok", 3, {"problems": []}),
            ),
            run_status="completed",
            locale_resolved="vi",
            locale_source="detected",
            autopilot_outcome="sent",
            autopilot_verdict="sent_ok",
            knowledge_items=6,
            history_turns=2,
            model_calls=2,
            tool_calls=1,
            input_tokens=400,
            output_tokens=80,
            cache_read_tokens=1600,
            cache_write_tokens=0,
            cost_micro=1200,
            served_by=("anthropic:claude-sonnet-5", "anthropic:claude-sonnet-5"),
            grounded=True,
            scores={
                "needs_human": True,
                "intent": True,
                "tool": True,
                "sources": True,
                "amounts": True,
                "forbidden": True,
                "situation": True,
                "grounded": True,
            },
        ),
        PipelineTrace(
            task_id="t-2",
            shop="fashion_a",
            category="handoff_explicit",
            locale="en",
            expected_needs_human=True,
            stages=StageTimings(
                ingest_ms=10.0,
                policy_ms=22.0,
                agent_ms=0.0,
                autopilot_ms=0.0,
                total_ms=32.0,
            ),
            steps=(),
            run_status="skipped",
            skip_reason="handling_waiting",
            locale_resolved="en",
            locale_source="widget_hint",
            handling="waiting_human",
            ticket=True,
            autopilot_verdict="held",
            model_calls=0,
            cost_micro=0,
            scores={"needs_human": True, "situation": True},
        ),
        PipelineTrace(
            task_id="t-3",
            shop="tech_d",
            category="price_quote",
            locale="ja",
            expected_needs_human=False,
            stages=StageTimings(
                ingest_ms=14.0,
                policy_ms=20.0,
                agent_ms=950.0,
                autopilot_ms=10.0,
                total_ms=994.0,
            ),
            steps=(
                StepTiming("rule", "gate", "pass", 2),
                StepTiming("rule", "context", "ok", 8, {"knowledge_items": 0, "history": 0}),
                StepTiming("llm", "classify", "ok", 210),
                StepTiming(
                    "tool", "search_products", "ok", 30, {"records": 0, "stale_catalog": True}
                ),
                StepTiming("tool", "get_product", "not_found", 12, {"records": 0}),
                StepTiming("llm", "llm", "ok", 650),
                StepTiming(
                    "validate",
                    "draft",
                    "ungrounded",
                    5,
                    {
                        "problems": ["unknown_amount"],
                        "normalized_sources": 1,
                        "multi_question": True,
                    },
                ),
            ),
            run_status="completed",
            locale_resolved="ja",
            locale_source="default",
            autopilot_outcome="locale_not_enabled",
            autopilot_verdict="missed",
            knowledge_items=0,
            history_turns=0,
            stale_catalog_hits=1,
            model_calls=2,
            tool_calls=2,
            tool_errors=1,
            tool_zero_records=1,
            input_tokens=600,
            output_tokens=100,
            cache_read_tokens=1400,
            cache_write_tokens=200,
            cost_micro=1800,
            served_by=("openai:gpt-5", "openai:gpt-5"),
            grounded=False,
            validate_problems=("unknown_amount",),
            normalized_sources=1,
            multi_question=True,
            scores={
                "needs_human": True,
                "intent": True,
                "amounts": False,
                "situation": True,
                "grounded": False,
            },
        ),
    ]


def test_latency_stats_distribution_and_empty() -> None:
    empty = latency_stats([])
    assert empty.count == 0
    assert empty.p50_ms is None

    st = latency_stats([10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
    assert st.count == 10
    assert st.min_ms == 10.0
    assert st.max_ms == 100.0
    assert st.mean_ms == 55.0
    assert st.p50_ms == 55.0
    assert st.p95_ms == 95.5
    assert st.p99_ms == 99.1


def test_summarize_pipeline_all_four_pillars() -> None:
    s = summarize_pipeline(_sample_traces(), etl_audits=_sample_etl_audits(), wall_clock_s=2.0)

    # Pillar 1: Data & ETL
    etl = s["data_etl"]
    assert etl["shops_audited"] == 2
    assert etl["catalog_total_rows"] == 100
    assert etl["catalog_valid_rows"] == 98
    assert etl["catalog_valid_rate"] == 0.98
    assert etl["policy_doc_coverage_rate"] == 0.5
    assert etl["runtime_input"]["avg_knowledge_items"] == 3.0
    assert etl["runtime_input"]["zero_knowledge_runs"] == 1
    assert etl["runtime_input"]["stale_catalog_hits"] == 1
    assert etl["runtime_input"]["locale_source"]["widget_hint"] == 1

    # Pillar 2: Model & Output quality
    mq = s["model_quality"]
    assert mq["dimensions"]["needs_human"]["rate"] == 1.0
    assert mq["dimensions"]["amounts"]["rate"] == 0.5
    assert mq["validation"]["grounded_rate"] == 0.5
    assert mq["validation"]["problems"] == {"unknown_amount": 1}
    assert mq["retrieval"]["zero_record_count"] == 1
    assert mq["autopilot_verdict"]["counts"] == {"sent_ok": 1, "held": 1, "missed": 1}
    assert mq["autopilot_verdict"]["sent_bad_rate"] == 0.0

    # Pillar 3: System & Operations
    ops = s["system_ops"]
    assert ops["throughput_tps"] == 1.5
    assert ops["stages"]["total"]["max_ms"] == 994.0
    assert ops["steps"]["tool:search_products"]["count"] == 2
    assert ops["steps"]["tool:get_product"]["error_rate"] == 1.0
    assert ops["reliability"]["llm_free_count"] == 1
    assert ops["reliability"]["error_rate"] == 0.0
    assert ops["reliability"]["tool_error_count"] == 1

    # Pillar 4: Cost & Resources
    cr = s["cost_resources"]
    assert cr["cost"]["total_micro"] == 3000
    assert cr["cost"]["avg_micro_per_task"] == 1000.0
    assert cr["cost"]["cost_per_completed_micro"] == 1500.0
    assert cr["tokens"]["cache_hit_rate"] == 0.75
    assert cr["model_calls"]["total"] == 4
    assert cr["tool_calls"]["total"] == 3


def test_check_sla_pass_and_violations() -> None:
    s = summarize_pipeline(_sample_traces(), etl_audits=_sample_etl_audits())
    lenient = PipelineSLA(
        min_catalog_valid_rate=0.95,
        max_total_p95_ms=1500.0,
        max_error_rate=0.05,
        min_cache_hit_rate=0.50,
        max_avg_cost_micro=2000.0,
    )
    assert check_sla(s, lenient) == []

    strict = PipelineSLA(
        min_catalog_valid_rate=0.99,
        max_total_p95_ms=500.0,
        min_cache_hit_rate=0.90,
        max_ungrounded_rate=0.10,
        max_tool_error_rate=0.10,
        max_avg_cost_micro=500.0,
    )
    violations = check_sla(s, strict)
    assert len(violations) == 6
    joined = "\n".join(violations)
    assert "data_etl.catalog_valid_rate" in joined
    assert "system_ops.total.p95_ms" in joined
    assert "cost_resources.cache_hit_rate" in joined


def test_compare_pipeline_summaries_detects_regressions() -> None:
    before = summarize_pipeline(_sample_traces())
    slower = [
        PipelineTrace(
            task_id=t.task_id,
            shop=t.shop,
            category=t.category,
            locale=t.locale,
            expected_needs_human=t.expected_needs_human,
            stages=StageTimings(
                ingest_ms=t.stages.ingest_ms,
                policy_ms=t.stages.policy_ms,
                agent_ms=t.stages.agent_ms * 1.5,
                autopilot_ms=t.stages.autopilot_ms,
                total_ms=t.stages.total_ms * 1.5,
            ),
            run_status="failed" if t.task_id == "t-3" else t.run_status,
            model_calls=t.model_calls,
            input_tokens=t.input_tokens * 2,
            cache_read_tokens=t.cache_read_tokens // 2,
            cost_micro=t.cost_micro * 2,
        )
        for t in _sample_traces()
    ]
    after = summarize_pipeline(slower)
    regs, deltas = compare_pipeline_summaries(before, after)
    assert len(regs) == 4
    assert deltas["total_p95_ms"]["delta_pct"] > 0.2
    assert deltas["avg_cost_micro"]["delta_pct"] > 0.15
    assert deltas["error_rate"]["delta"] > 0.02
    assert deltas["cache_hit_rate"]["delta"] < -0.05


def test_jsonl_roundtrip_and_cli_from_raw_and_etl_only(tmp_path: Path) -> None:
    raw_path = tmp_path / "traces.jsonl"
    out_md = tmp_path / "report.md"
    out_json = tmp_path / "summary.json"
    traces = _sample_traces()
    save_traces_jsonl(raw_path, traces)

    loaded = load_traces_jsonl(raw_path)
    assert loaded == traces

    rc_pass = run_pipeline_eval.main(
        [
            "--from-raw",
            str(raw_path),
            "--max-p95-ms",
            "1500",
            "--min-cache-hit-rate",
            "0.7",
            "--out",
            str(out_md),
            "--json-out",
            str(out_json),
        ]
    )
    assert rc_pass == 0
    md_text = out_md.read_text(encoding="utf-8")
    assert "## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)" in md_text
    assert "## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)" in md_text
    assert "## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)" in md_text
    assert "## 4. Chi phí & tài nguyên (Cost & Resource efficiency)" in md_text
    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["sla_violations"] == []

    rc_fail = run_pipeline_eval.main(["--from-raw", str(raw_path), "--max-p95-ms", "100"])
    assert rc_fail == 1

    # Offline Pillar 1 ETL audit against the real 12 sim_shop datasets
    rc_etl = run_pipeline_eval.main(["--etl-only", "--shops", "fashion_a,tech_d"])
    assert rc_etl == 0

    # Offline 4-pillar domain pipeline benchmark on sim_shop (no DB required)
    rc_offline = run_pipeline_eval.main(
        ["--offline-pipeline", "--dataset", "sim_shop", "--limit", "10"]
    )
    assert rc_offline == 0


def test_bitext_adapter_maps_hf_rows(monkeypatch) -> None:
    import io

    from pipeline import public_datasets

    sample_payload = json.dumps(
        {
            "rows": [
                {
                    "row_idx": 0,
                    "row": {
                        "instruction": "I want to talk to a human agent",
                        "category": "CONTACT",
                        "intent": "contact_human_agent",
                        "response": "...",
                    },
                },
                {
                    "row_idx": 1,
                    "row": {
                        "instruction": "What are the delivery options?",
                        "category": "SHIPPING",
                        "intent": "delivery_options",
                        "response": "...",
                    },
                },
            ]
        }
    ).encode("utf-8")

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(
        public_datasets.urllib.request, "urlopen", lambda *_a, **_kw: _FakeResp(sample_payload)
    )
    tasks = public_datasets.fetch_bitext_tasks(limit=2)
    assert len(tasks) == 2
    assert tasks[0]["id"] == "bitext-0"
    assert tasks[0]["expected"]["needs_human"] is True
    assert tasks[1]["expected"]["needs_human"] is False
    assert "shipping" in tasks[1]["expected"]["intents_any"]


def test_render_markdown_report_contains_four_pillars() -> None:
    s = summarize_pipeline(_sample_traces(), etl_audits=_sample_etl_audits(), wall_clock_s=1.5)
    md = render_markdown_report(
        s, mode="fake-llm", sla_violations=["system_ops.total.p95_ms: fail"]
    )
    assert "## 1. Chất lượng dữ liệu & đầu vào (Data & ETL)" in md
    assert "## 2. Hiệu năng mô hình & đầu ra (Model & Output quality)" in md
    assert "## 3. Hiệu năng hệ thống & vận hành (Latency, Throughput, Reliability)" in md
    assert "## 4. Chi phí & tài nguyên (Cost & Resource efficiency)" in md
    assert "## SLA Gate: FAILED" in md
