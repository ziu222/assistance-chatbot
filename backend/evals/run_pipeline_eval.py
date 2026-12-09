"""4-Pillar Pipeline Eval Runner for Atlas.

Measures all 4 operational pillars across the real Atlas runtime pipeline:
  1. Data & ETL quality (`data_etl`) — catalog CSV/marketplace parsing, FAQ/policy coverage,
     stale catalog hits, locale resolution & context size.
  2. Model & Output quality (`model_quality`) — 11 scoring dimensions + Wilson 95% CI,
     Autopilot safety verdict (`sent_bad`), grounding/validation problems, tool retrieval hits.
  3. System & Operations (`system_ops`) — stage latency (`ingest`, `policy`, `agent`, `autopilot`,
     `total`), internal `agent_run_steps` latency, throughput, error/timeout/budget rates.
  4. Cost & Resources (`cost_resources`) — cost (µUSD/USD), tokens, prompt cache hit rate,
     model calls, tool calls, models served.

Examples:
    # Offline Data & ETL audit only (no DB, no LLM):
    uv run --project backend --extra dev python backend/evals/run_pipeline_eval.py --etl-only

    # Offline end-to-end smoke benchmark against eval DB (no external LLM calls):
    uv run --project backend --extra dev python backend/evals/run_pipeline_eval.py \
        --fake --per-category 2 --sla backend/evals/pipeline/default_sla.json

    # Live LLM pipeline benchmark with raw JSONL + Markdown + JSON summary:
    uv run --project backend --extra dev python backend/evals/run_pipeline_eval.py \
        --per-category 4 --concurrency 4 --max-cost-usd 1 \
        --raw backend/evals/results/pipeline.jsonl \
        --out docs/evals/pipeline-eval.md \
        --json-out backend/evals/results/pipeline-summary.json

    # Re-analyze saved JSONL without DB and compare against a previous baseline:
    uv run --project backend --extra dev python backend/evals/run_pipeline_eval.py \
        --from-raw backend/evals/results/pipeline.jsonl \
        --compare backend/evals/results/pipeline-prev.jsonl \
        --sla backend/evals/pipeline/default_sla.json
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[0] / "src"))
sys.path.insert(0, str(ROOT))

import run_eval  # noqa: E402
from pipeline.metrics import (  # noqa: E402
    PipelineSLA,
    PipelineTrace,
    ShopEtlAudit,
    StageTimings,
    StepTiming,
    check_sla,
    compare_pipeline_summaries,
    load_traces_jsonl,
    render_markdown_report,
    save_traces_jsonl,
    summarize_pipeline,
)
from scoring import (  # noqa: E402
    Outcome,
    autopilot_verdict,
    filter_tasks_by_split,
    score,
)
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.config.settings import get_settings  # noqa: E402
from app.modules.agent_management.infrastructure.templates import get_template  # noqa: E402
from app.modules.agent_runtime.infrastructure.run_requests import RunRequest  # noqa: E402
from app.modules.agent_runtime.llm.factory import build_llm  # noqa: E402
from app.modules.agent_runtime.runner import AgentRunner  # noqa: E402
from app.modules.conversation_policy.stage import PolicyStage  # noqa: E402
from app.modules.knowledge.domain.catalog_csv import CatalogCsvError, parse_catalog_csv  # noqa: E402
from app.modules.knowledge.infrastructure.catalog_sync import market_items  # noqa: E402
from app.modules.outbound.stage import AutopilotStage  # noqa: E402
from app.shared.infrastructure.db import create_session_factory  # noqa: E402


def audit_shop_etl(shop_key: str) -> ShopEtlAudit:
    """Measure Pillar 1 (Data & ETL) quality by parsing a shop's catalog, FAQ, and policy."""
    t0 = time.perf_counter()
    folder = run_eval.SIM / "shops" / shop_key
    meta = json.loads((folder / "shop.json").read_text(encoding="utf-8"))
    listing = folder / "raw_listing.json"
    missing_url = 0
    zero_stock = 0

    def _is_zero_stock(item: Any) -> bool:
        variants = getattr(item, "variants", None) or ()
        if variants:
            return all(int(v.get("stock", 0)) <= 0 for v in variants)
        return getattr(item, "stock_status", None) == "out_of_stock"

    if listing.exists():
        data = json.loads(listing.read_text(encoding="utf-8"))
        items, errors = market_items(data["items"])
        source = "tiktok" if data["source"].startswith("tiktok") else "shopee"
        valid_rows = len(items)
        error_rows = len(errors)
        total_rows = valid_rows + error_rows
        for item in items:
            if not getattr(item, "url", None):
                missing_url += 1
            if _is_zero_stock(item):
                zero_stock += 1
    else:
        raw = (folder / "catalog.csv").read_text(encoding="utf-8")
        source = "csv"
        try:
            items = parse_catalog_csv(raw)
            valid_rows = len(items)
            error_rows = 0
        except CatalogCsvError as exc:
            items = []
            valid_rows = 0
            error_rows = len(exc.errors)
        total_rows = valid_rows + error_rows
        for item in items:
            if not getattr(item, "url", None):
                missing_url += 1
            if _is_zero_stock(item):
                zero_stock += 1

    faq_file = folder / "faq.json"
    faq_count = len(json.loads(faq_file.read_text(encoding="utf-8"))) if faq_file.exists() else 0
    policy_file = folder / "policy.md"
    has_policy = policy_file.exists() and bool(policy_file.read_text(encoding="utf-8").strip())
    sections_count = len(meta.get("knowledge", {}).get("sections", ()))

    return ShopEtlAudit(
        shop=shop_key,
        catalog_source=source,
        catalog_total_rows=total_rows,
        catalog_valid_rows=valid_rows,
        catalog_error_rows=error_rows,
        catalog_missing_url=missing_url,
        catalog_zero_stock=zero_stock,
        faq_count=faq_count,
        has_policy_doc=has_policy,
        policy_sections_count=sections_count,
        etl_duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
    )


async def _read_pipeline_trace(
    factory,
    shop: run_eval.Shop,
    task: dict[str, Any],
    req: RunRequest,
    stages: StageTimings,
    *,
    autopilot_intents: frozenset[str],
    currency: str,
) -> PipelineTrace:
    """Query DB tables populated by the real pipeline to assemble a 4-pillar `PipelineTrace`."""
    params = {"t": shop.tenant_id, "c": req.conversation_id}
    async with factory() as s:
        run = (
            await s.execute(
                text(
                    "SELECT id, status, skip_reason, intents, cost_micro, error_code "
                    "FROM agent_runs "
                    "WHERE tenant_id = :t AND conversation_id = :c "
                    "ORDER BY started_at DESC LIMIT 1"
                ),
                params,
            )
        ).first()

        steps: list[StepTiming] = []
        tools: list[str] = []
        tool_calls = tool_errors = tool_zero_records = stale_catalog_hits = 0
        knowledge_items = history_turns = 0
        validate_problems: list[str] = []
        normalized_sources = 0
        multi_question = False
        draft_row = None
        autopilot_outcome: str | None = None
        served_by: list[str] = []
        in_tok = out_tok = cr_tok = cw_tok = 0
        model_calls = 0

        if run is not None:
            run_id = run[0]
            step_rows = list(
                await s.execute(
                    text(
                        "SELECT kind, name, status, duration_ms, detail "
                        "FROM agent_run_steps WHERE run_id = :r ORDER BY id"
                    ),
                    {"r": run_id},
                )
            )
            for kind, name, status, duration_ms, detail in step_rows:
                meta = detail if isinstance(detail, dict) else {}
                steps.append(
                    StepTiming(
                        kind=str(kind),
                        name=str(name),
                        status=str(status),
                        duration_ms=int(duration_ms or 0),
                        detail=meta,
                    )
                )
                if kind == "rule" and name == "context":
                    knowledge_items = int(meta.get("knowledge_items", 0))
                    history_turns = int(meta.get("history", 0))
                elif kind == "tool":
                    tools.append(str(name))
                    tool_calls += 1
                    if meta.get("stale_catalog"):
                        stale_catalog_hits += 1
                    if status != "ok":
                        tool_errors += 1
                    elif int(meta.get("records", 0)) == 0:
                        tool_zero_records += 1
                elif kind == "validate" and name == "draft":
                    validate_problems = [str(p) for p in meta.get("problems", ())]
                    normalized_sources = int(meta.get("normalized_sources", 0))
                    multi_question = bool(meta.get("multi_question", False))
                elif name == "send_gate" and status == "blocked":
                    autopilot_outcome = str(meta.get("reason") or "blocked")

            draft_row = (
                await s.execute(
                    text(
                        "SELECT text, sources, grounded, needs_human, reason "
                        "FROM agent_drafts WHERE run_id = :r"
                    ),
                    {"r": run_id},
                )
            ).first()

            usage_rows = list(
                await s.execute(
                    text(
                        "SELECT provider, model, input_tokens, output_tokens, "
                        "cache_read_tokens, cache_write_tokens "
                        "FROM usage_events WHERE run_id = :r ORDER BY id"
                    ),
                    {"r": run_id},
                )
            )
            model_calls = len(usage_rows)
            served_by = [f"{r[0]}:{r[1]}" for r in usage_rows]
            in_tok = sum(int(r[2] or 0) for r in usage_rows)
            out_tok = sum(int(r[3] or 0) for r in usage_rows)
            cr_tok = sum(int(r[4] or 0) for r in usage_rows)
            cw_tok = sum(int(r[5] or 0) for r in usage_rows)

            sent = (
                await s.execute(
                    text(
                        "SELECT 1 FROM messages WHERE conversation_id = :c AND sender_type = 'bot'"
                    ),
                    params,
                )
            ).first()
            if sent is not None:
                autopilot_outcome = "sent"

        conv_row = (
            await s.execute(
                text("SELECT handling, locale, locale_source FROM conversations WHERE id = :c"),
                params,
            )
        ).first()
        handling = str(conv_row[0]) if conv_row else "bot"
        locale_resolved = conv_row[1] if conv_row else None
        locale_source = conv_row[2] if conv_row else None

        ticket_count = (
            await s.execute(
                text("SELECT count(*) FROM handoff_requests WHERE conversation_id = :c"),
                params,
            )
        ).scalar_one()

        situation = (
            await s.execute(
                text(
                    "SELECT situation FROM policy_decisions "
                    "WHERE conversation_id = :c AND to_sequence = :q"
                ),
                params | {"q": req.to_sequence},
            )
        ).scalar()

    draft_sources = [
        shop.sku_by_id.get(x["id"], x["id"])
        for x in (draft_row[1] if draft_row else [])
        if x.get("type") == "product"
    ]
    outcome = Outcome(
        run_status=run[1] if run else None,
        skip_reason=run[2] if run else None,
        intents=list(run[3] or []) if run else [],
        tools=tools,
        draft_text=draft_row[0] if draft_row else None,
        draft_sources=draft_sources,
        grounded=draft_row[2] if draft_row else None,
        draft_needs_human=draft_row[3] if draft_row else None,
        draft_reason=draft_row[4] if draft_row else None,
        handling=handling,
        ticket=int(ticket_count) > 0,
        situation=situation,
        latency_ms=int(stages.total_ms),
        cost_micro=int(run[4] or 0) if run else 0,
        served_by=served_by,
        autopilot=autopilot_outcome,
        error_code=run[5] if run else None,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cache_read_tokens=cr_tok,
        cache_write_tokens=cw_tok,
    )
    expected = task.get("expected", {})
    task_score = score(expected, outcome, currency=currency) if expected else None
    verdict = (
        autopilot_verdict(expected, outcome, task_score, autopilot_intents)
        if autopilot_intents and task_score is not None
        else None
    )

    return PipelineTrace(
        task_id=str(task["id"]),
        shop=str(task["shop"]),
        category=str(task["category"]),
        locale=str(task.get("locale", "vi")),
        expected_needs_human=bool(expected.get("needs_human", False)),
        stages=stages,
        steps=tuple(steps),
        run_status=outcome.run_status,
        skip_reason=outcome.skip_reason,
        error_code=outcome.error_code,
        locale_resolved=locale_resolved,
        locale_source=locale_source,
        handling=handling,
        ticket=outcome.ticket,
        situation=situation,
        autopilot_outcome=autopilot_outcome,
        autopilot_verdict=verdict,
        knowledge_items=knowledge_items,
        history_turns=history_turns,
        stale_catalog_hits=stale_catalog_hits,
        model_calls=model_calls,
        tool_calls=tool_calls,
        tool_errors=tool_errors,
        tool_zero_records=tool_zero_records,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cache_read_tokens=cr_tok,
        cache_write_tokens=cw_tok,
        cost_micro=outcome.cost_micro,
        served_by=tuple(served_by),
        grounded=outcome.grounded,
        validate_problems=tuple(validate_problems),
        normalized_sources=normalized_sources,
        multi_question=multi_question,
        scores=dataclasses.asdict(task_score) if task_score is not None else {},
    )


async def _run_single_task(
    factory,
    shop: run_eval.Shop,
    task: dict[str, Any],
    llm,
    *,
    autopilot_intents: frozenset[str],
    currency: str,
) -> PipelineTrace:
    use_autopilot = bool(autopilot_intents)
    visitor = f"pipe-{task['id']}-{uuid4().hex[:6]}"
    task_locale = task.get("locale")
    conv = None
    for h in task["history"]:
        if h["who"] == "khach":
            conv = (
                await run_eval.customer_says(
                    factory, shop, visitor, h["text"], locale_hint=task_locale
                )
            ).conversation_id
        else:
            async with factory() as s, s.begin():
                await run_eval.add_shop_line(s, shop.tenant_id, conv, shop.connection_id, h["text"])

    t_ingest_start = time.perf_counter()
    first = None
    res = None
    for m in task["messages"]:
        res = await run_eval.customer_says(
            factory, shop, visitor, m["text"], locale_hint=task_locale
        )
        first = first or res.sequence
    ingest_ms = (time.perf_counter() - t_ingest_start) * 1000.0

    at = datetime.fromisoformat(task["messages"][0]["at"])
    req = RunRequest(
        conversation_id=res.conversation_id,
        tenant_id=shop.tenant_id,
        from_sequence=first,
        to_sequence=res.sequence,
        first_seen_at=at,
        due_at=at,
        lease_token=uuid4(),
        attempts=1,
    )

    agent_ms = 0.0
    autopilot_wrapper_ms = 0.0
    runner = AgentRunner(factory, llm)

    async def timed_agent(r: RunRequest) -> None:
        nonlocal agent_ms
        t0 = time.perf_counter()
        try:
            await runner.handle(r)
        finally:
            agent_ms = (time.perf_counter() - t0) * 1000.0

    next_handler = timed_agent
    if use_autopilot:
        ap_stage = AutopilotStage(factory, timed_agent)

        async def timed_autopilot(r: RunRequest) -> None:
            nonlocal autopilot_wrapper_ms
            t0 = time.perf_counter()
            try:
                await ap_stage.handle(r)
            finally:
                autopilot_wrapper_ms = (time.perf_counter() - t0) * 1000.0

        next_handler = timed_autopilot

    t_policy_start = time.perf_counter()
    try:
        await PolicyStage(factory, next_handler, clock=lambda: at).handle(req)
    except Exception:
        pass
    policy_total_ms = (time.perf_counter() - t_policy_start) * 1000.0

    autopilot_ms = max(0.0, autopilot_wrapper_ms - agent_ms) if use_autopilot else 0.0
    downstream_ms = autopilot_wrapper_ms if use_autopilot else agent_ms
    policy_ms = max(0.0, policy_total_ms - downstream_ms)
    total_ms = ingest_ms + policy_total_ms

    stages = StageTimings(
        ingest_ms=round(ingest_ms, 2),
        policy_ms=round(policy_ms, 2),
        agent_ms=round(agent_ms, 2),
        autopilot_ms=round(autopilot_ms, 2),
        total_ms=round(total_ms, 2),
    )
    return await _read_pipeline_trace(
        factory,
        shop,
        task,
        req,
        stages,
        autopilot_intents=autopilot_intents,
        currency=currency,
    )


def _load_sla(args: argparse.Namespace) -> PipelineSLA | None:
    data: dict[str, Any] = {}
    if args.sla:
        data.update(json.loads(Path(args.sla).read_text(encoding="utf-8")))
    if args.max_p95_ms is not None:
        data["max_total_p95_ms"] = args.max_p95_ms
    if args.max_error_rate is not None:
        data["max_error_rate"] = args.max_error_rate
    if args.min_cache_hit_rate is not None:
        data["min_cache_hit_rate"] = args.min_cache_hit_rate
    return PipelineSLA.from_dict(data) if data else None


def _load_baseline_summary(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".jsonl":
        return summarize_pipeline(load_traces_jsonl(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["summary"] if "summary" in data else data


def _all_shop_keys() -> list[str]:
    return sorted(p.name for p in (run_eval.SIM / "shops").iterdir() if p.is_dir())


async def _execute_live(
    args: argparse.Namespace,
) -> tuple[list[PipelineTrace], list[ShopEtlAudit], float, str]:
    run_eval.TEMPLATE_VERSION = args.template_version
    autopilot_intents = frozenset(x.strip() for x in (args.autopilot or "").split(",") if x.strip())
    run_eval.AUTOPILOT = autopilot_intents

    settings = get_settings()
    url = run_eval.eval_url(settings.database_url)
    await run_eval.recreate(url)
    engine = create_async_engine(url)
    factory = create_session_factory(engine)

    all_tasks = json.loads((run_eval.SIM / "tasks.json").read_text(encoding="utf-8"))
    if args.locale:
        want = args.locale.strip().lower()
        all_tasks = [t for t in all_tasks if t.get("locale", "vi") == want]
    all_tasks = filter_tasks_by_split(all_tasks, args.split, args.holdout_ratio)
    if args.categories:
        wanted = {x.strip() for x in args.categories.split(",") if x.strip()}
        all_tasks = [t for t in all_tasks if t["category"] in wanted]
    if args.shops:
        wanted = {x.strip() for x in args.shops.split(",") if x.strip()}
        all_tasks = [t for t in all_tasks if t["shop"] in wanted]
    tasks = run_eval.sample(all_tasks, args.per_category)

    shops: dict[str, run_eval.Shop] = {}
    currencies: dict[str, str] = {}
    etl_audits: list[ShopEtlAudit] = []
    for key in sorted({t["shop"] for t in tasks}):
        etl_audits.append(audit_shop_etl(key))
        meta = json.loads((run_eval.SIM / "shops" / key / "shop.json").read_text(encoding="utf-8"))
        currencies[key] = meta.get("currency", "VND")
        shops[key] = await run_eval.load_shop(factory, key)

    if args.fake:
        llm, mode = run_eval.GenericFake(), "fake-llm"
    else:
        tpl = get_template(run_eval.TEMPLATE, run_eval.TEMPLATE_VERSION)
        llm, _ = build_llm(
            settings, {f"{tpl.key}.v{tpl.version}": {tpl.routes.classify, tpl.routes.draft}}
        )
        mode = "live-llm"
    if autopilot_intents:
        mode += "+autopilot"

    sem = asyncio.Semaphore(max(1, args.concurrency))
    cost_cap_micro = int(args.max_cost_usd * 1_000_000) if args.max_cost_usd else None
    spent_micro = 0
    traces: list[PipelineTrace] = []
    started = time.perf_counter()

    async def worker(task: dict[str, Any]) -> None:
        nonlocal spent_micro
        async with sem:
            if cost_cap_micro is not None and spent_micro >= cost_cap_micro:
                return
            trace = await _run_single_task(
                factory,
                shops[task["shop"]],
                task,
                llm,
                autopilot_intents=autopilot_intents,
                currency=currencies[task["shop"]],
            )
            spent_micro += trace.cost_micro
            traces.append(trace)

    await asyncio.gather(*(worker(t) for t in tasks))
    wall_clock_s = time.perf_counter() - started
    await engine.dispose()
    return traces, etl_audits, wall_clock_s, mode


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="4-pillar Atlas pipeline evaluation suite.")
    ap.add_argument("--fake", action="store_true", help="use offline GenericFake LLM (zero cost)")
    ap.add_argument(
        "--etl-only",
        action="store_true",
        help="run offline Pillar 1 (Data & ETL) audit across all sim_shop shops (no DB required)",
    )
    ap.add_argument(
        "--from-raw",
        help="analyze an existing pipeline JSONL file without running the DB/pipeline",
    )
    ap.add_argument("--per-category", type=int, default=None, help="tasks per category")
    ap.add_argument("--categories", help="comma-separated categories")
    ap.add_argument("--shops", help="comma-separated shop keys")
    ap.add_argument("--locale", help="filter tasks by locale (vi, en, ja)")
    ap.add_argument("--split", choices=("all", "dev", "holdout"), default="all")
    ap.add_argument("--holdout-ratio", type=float, default=0.25)
    ap.add_argument("--template-version", type=int, default=None)
    ap.add_argument("--autopilot", help="comma-separated intents to enable AutopilotStage")
    ap.add_argument("--concurrency", type=int, default=4, help="parallel tasks (default 4)")
    ap.add_argument("--max-cost-usd", type=float, default=None, help="cost cap in USD")
    ap.add_argument("--raw", help="write per-task PipelineTrace JSONL")
    ap.add_argument("--out", help="write Markdown report")
    ap.add_argument("--json-out", help="write aggregated summary JSON")
    ap.add_argument("--sla", help="path to SLA thresholds JSON (e.g. pipeline/default_sla.json)")
    ap.add_argument("--max-p95-ms", type=float, default=None, help="override SLA total p95 ms")
    ap.add_argument("--max-error-rate", type=float, default=None, help="override SLA error rate")
    ap.add_argument(
        "--min-cache-hit-rate", type=float, default=None, help="override SLA min cache hit rate"
    )
    ap.add_argument(
        "--compare",
        help="baseline summary JSON or raw JSONL to detect latency/cost/error regressions",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    etl_audits: list[ShopEtlAudit] = []
    if args.etl_only:
        shop_keys = (
            [x.strip() for x in args.shops.split(",") if x.strip()]
            if args.shops
            else _all_shop_keys()
        )
        etl_audits = [audit_shop_etl(k) for k in shop_keys]
        traces: list[PipelineTrace] = []
        wall_clock_s = None
        mode = "etl-only"
    elif args.from_raw:
        traces = load_traces_jsonl(Path(args.from_raw))
        wall_clock_s = None
        mode = f"from-raw:{Path(args.from_raw).name}"
    else:
        traces, etl_audits, wall_clock_s, mode = asyncio.run(_execute_live(args))

    if args.raw:
        save_traces_jsonl(Path(args.raw), traces)

    summary = summarize_pipeline(traces, etl_audits=etl_audits, wall_clock_s=wall_clock_s)
    sla = _load_sla(args)
    sla_violations = check_sla(summary, sla) if sla else []

    comparison = None
    regressions: list[str] = []
    if args.compare:
        baseline = _load_baseline_summary(Path(args.compare))
        regressions, deltas = compare_pipeline_summaries(baseline, summary)
        comparison = (regressions, deltas)

    if args.json_out:
        out_json = Path(args.json_out)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(
                {
                    "summary": summary,
                    "sla_violations": sla_violations,
                    "regressions": regressions,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    md = render_markdown_report(
        summary,
        mode=mode,
        sla_violations=sla_violations,
        comparison=comparison,
    )
    if args.out:
        out_md = Path(args.out)
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(md, encoding="utf-8")

    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 1 if (sla_violations or regressions) else 0


if __name__ == "__main__":
    raise SystemExit(main())
