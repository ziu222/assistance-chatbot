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
from pipeline.public_datasets import fetch_bitext_tasks  # noqa: E402
from scoring import (  # noqa: E402
    Outcome,
    autopilot_verdict,
    filter_tasks_by_split,
    score,
)
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402

from app.config.settings import Settings, get_settings  # noqa: E402
from app.modules.agent_management.infrastructure.templates import get_template  # noqa: E402
from app.modules.agent_runtime.infrastructure.run_requests import RunRequest  # noqa: E402
from app.modules.agent_runtime.llm.factory import build_backends, build_llm  # noqa: E402
from app.modules.agent_runtime.llm.failover import FailoverLLM  # noqa: E402
from app.modules.agent_runtime.llm.port import LLMRequest, Target, Turn, Usage  # noqa: E402
from app.modules.agent_runtime.llm.pricing import cost_micro as llm_cost_micro  # noqa: E402
from app.modules.agent_runtime.prompts import (  # noqa: E402
    CLASSIFY,
    DRAFT,
    SAFETY,
    reply_policy_block,
)
from app.modules.agent_runtime.rules import apply_rules  # noqa: E402
from app.modules.agent_runtime.runner import AgentRunner  # noqa: E402
from app.modules.agent_runtime.schemas import ClassifyOut, DraftOut  # noqa: E402
from app.modules.agent_runtime.validation import extract_amounts, validate_draft  # noqa: E402
from app.modules.conversation_policy.domain.policy import (  # noqa: E402
    PolicyConfig,
    detect_handoff,
)
from app.modules.conversation_policy.stage import PolicyStage  # noqa: E402
from app.modules.knowledge.domain.catalog_csv import CatalogCsvError, parse_catalog_csv  # noqa: E402
from app.modules.knowledge.infrastructure.catalog_sync import market_items  # noqa: E402
from app.modules.outbound.stage import AutopilotStage  # noqa: E402
from app.shared.domain.locale_detect import detect_conversation_locale  # noqa: E402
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
                        "SELECT kind, name, status, latency_ms, detail "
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


def _load_dataset_tasks(args: argparse.Namespace) -> list[dict[str, Any]]:
    if args.dataset == "bitext":
        tasks = fetch_bitext_tasks(limit=args.limit or 100, offset=args.offset or 0)
    else:
        tasks = json.loads((run_eval.SIM / "tasks.json").read_text(encoding="utf-8"))
        if args.locale:
            want = args.locale.strip().lower()
            tasks = [t for t in tasks if t.get("locale", "vi") == want]
        tasks = filter_tasks_by_split(tasks, args.split, args.holdout_ratio)
        if args.categories:
            wanted = {x.strip() for x in args.categories.split(",") if x.strip()}
            tasks = [t for t in tasks if t["category"] in wanted]
        if args.shops:
            wanted = {x.strip() for x in args.shops.split(",") if x.strip()}
            tasks = [t for t in tasks if t["shop"] in wanted]
        tasks = run_eval.sample(tasks, args.per_category)
        if args.limit:
            tasks = tasks[: args.limit]
    return tasks


def _build_shop_knowledge_text(shop_key: str) -> tuple[str, set[tuple[str, str]], int]:
    """Load FAQ + policy text from sim_shop folder for zero-DB live-LLM drafting."""
    folder = run_eval.SIM / "shops" / shop_key
    if not folder.exists():
        return "<knowledge>\n</knowledge>", set(), 0
    blocks: list[str] = ["<knowledge>"]
    valid_sources: set[tuple[str, str]] = set()
    items = 0
    faq_file = folder / "faq.json"
    if faq_file.exists():
        for i, f in enumerate(json.loads(faq_file.read_text(encoding="utf-8"))):
            fid = f"faq-{i}"
            valid_sources.add(("faq", fid))
            blocks.append(f"[faq:{fid}] Q: {f['question']}\nA: {f['answer']}")
            items += 1
    policy_file = folder / "policy.md"
    if policy_file.exists():
        body = policy_file.read_text(encoding="utf-8").strip()
        if body:
            valid_sources.add(("doc", "policy-0"))
            blocks.append(f"[doc:policy-0]\n{body[:3000]}")
            items += 1
    blocks.append("</knowledge>")
    return "\n".join(blocks), valid_sources, items


async def _execute_offline_pipeline(
    args: argparse.Namespace,
) -> tuple[list[PipelineTrace], list[ShopEtlAudit], float, str]:
    """Run real Atlas domain stages (and optional live LLM) without requiring Postgres."""
    tasks = _load_dataset_tasks(args)
    shop_keys = sorted({t["shop"] for t in tasks}) if tasks else _all_shop_keys()
    etl_audits = [audit_shop_etl(k) for k in shop_keys if (run_eval.SIM / "shops" / k).exists()]

    llm = None
    tpl = None
    if args.live_llm:
        settings = Settings(_env_file=args.env_file) if args.env_file else get_settings()
        tpl = get_template(run_eval.TEMPLATE, args.template_version)
        if args.model:
            backends = build_backends(settings)
            provider = "openai" if args.model.startswith("gpt-") else "anthropic"
            override_routes = {
                tpl.routes.classify: (Target(provider, args.model, max_tokens=1024, timeout_s=45),),
                tpl.routes.draft: (Target(provider, args.model, max_tokens=2048, timeout_s=45),),
            }
            llm = FailoverLLM(override_routes, backends)
        else:
            llm, _ = build_llm(
                settings, {f"{tpl.key}.v{tpl.version}": {tpl.routes.classify, tpl.routes.draft}}
            )

    # Projected token profile when `--live-llm` is off.
    proj_provider, proj_model = "anthropic", "claude-haiku-5-5"
    proj_classify_usage = Usage(input=280, output=45, cache_read=420, cache_write=0)
    proj_draft_usage = Usage(input=360, output=110, cache_read=1600, cache_write=0)
    proj_turn_cost = llm_cost_micro(
        proj_provider, proj_model, proj_classify_usage
    ) + llm_cost_micro(proj_provider, proj_model, proj_draft_usage)

    knowledge_cache = {k: _build_shop_knowledge_text(k) for k in shop_keys}
    cost_cap_micro = int(args.max_cost_usd * 1_000_000) if args.max_cost_usd else None
    spent_micro = 0
    done_count = 0
    cfg = PolicyConfig()
    traces: list[PipelineTrace] = []
    sem = asyncio.Semaphore(max(1, args.concurrency))
    started = time.perf_counter()

    async def _run_one(task: dict[str, Any]) -> None:
        nonlocal spent_micro, done_count
        async with sem:
            if cost_cap_micro is not None and spent_micro >= cost_cap_micro:
                return
            trace = await _eval_offline_task(
                task,
                cfg=cfg,
                llm=llm,
                tpl=tpl,
                knowledge_cache=knowledge_cache,
                proj_provider=proj_provider,
                proj_model=proj_model,
                proj_classify_usage=proj_classify_usage,
                proj_draft_usage=proj_draft_usage,
                proj_turn_cost=proj_turn_cost,
            )
            spent_micro += trace.cost_micro
            traces.append(trace)
            done_count += 1
            if args.live_llm and (done_count % 25 == 0 or done_count == len(tasks)):
                elapsed = time.perf_counter() - started
                print(
                    f"[progress] {done_count}/{len(tasks)} tasks | "
                    f"${spent_micro / 1_000_000:.4f} | {elapsed:.1f}s",
                    file=sys.stderr,
                    flush=True,
                )

    await asyncio.gather(*(_run_one(t) for t in tasks))
    wall_clock_s = time.perf_counter() - started
    mode = f"live-llm-nodb:{args.dataset}" if args.live_llm else f"offline-pipeline:{args.dataset}"
    return traces, etl_audits, wall_clock_s, mode


async def _eval_offline_task(
    task: dict[str, Any],
    *,
    cfg: PolicyConfig,
    llm: Any,
    tpl: Any,
    knowledge_cache: dict[str, tuple[str, set[tuple[str, str]], int]],
    proj_provider: str,
    proj_model: str,
    proj_classify_usage: Usage,
    proj_draft_usage: Usage,
    proj_turn_cost: int,
) -> PipelineTrace:
    t_in0 = time.perf_counter()
    texts = [str(m.get("text") or "").strip() for m in task.get("messages", ())]
    non_empty = [x for x in texts if x]
    ingest_ms = (time.perf_counter() - t_in0) * 1000.0

    t_pol0 = time.perf_counter()
    loc_dec = detect_conversation_locale(
        non_empty,
        current_locale=None,
        current_source="default",
        supported_locales=("vi", "en", "ja"),
        default_locale="vi",
    )
    handoff_match = detect_handoff(cfg, non_empty, locale=loc_dec.locale)
    policy_ms = (time.perf_counter() - t_pol0) * 1000.0

    steps: list[StepTiming] = []
    t_ag0 = time.perf_counter()
    run_status: str | None = "completed"
    skip_reason: str | None = None
    error_code: str | None = None
    handling = "bot"
    ticket = False
    intents: list[str] = []
    draft_text: str | None = None
    draft_needs_human: bool | None = None
    draft_reason: str | None = None
    grounded: bool | None = None
    validate_problems: list[str] = []
    model_calls = 0
    in_tok = out_tok = cr_tok = cw_tok = 0
    cost = 0
    served: list[str] = []
    k_block, valid_sources, k_items = knowledge_cache.get(
        task["shop"], ("<knowledge>\n</knowledge>", set(), 0)
    )
    steps.append(
        StepTiming(
            "rule",
            "context",
            "ok",
            0,
            {"knowledge_items": k_items, "history": len(task.get("history", ()))},
        )
    )

    if not non_empty:
        run_status = "skipped"
        skip_reason = "no_customer_message"
    elif handoff_match is not None:
        run_status = "skipped"
        skip_reason = "handling_waiting"
        handling = "waiting_human"
        ticket = True
        steps.append(StepTiming("rule", "policy_handoff", "matched", int(policy_ms)))
    else:
        rule_out = apply_rules(non_empty, locale=loc_dec.locale)
        if rule_out is not None:
            steps.append(StepTiming("rule", rule_out.kind, "matched", 0))
            if rule_out.kind == "handoff":
                run_status = "handoff_suggested"
                draft_needs_human = True
                draft_reason = "handoff"
            else:
                draft_text = rule_out.reply
                grounded = True
                draft_needs_human = False
        elif llm is not None and tpl is not None:
            steps.append(StepTiming("rule", "router", "no_match", 0))
            transcript = "\n".join(f"Khách: {x}" for x in non_empty)
            deadline = time.monotonic() + 45.0
            try:
                t_c0 = time.perf_counter()
                c_res = await llm.complete(
                    LLMRequest(
                        route=tpl.routes.classify,
                        system_blocks=(
                            SAFETY,
                            CLASSIFY.format(
                                intents="\n".join(f"- {k}: {v}" for k, v in tpl.intents.items())
                            ),
                        ),
                        turns=(Turn(role="user", text=transcript),),
                        output_schema=ClassifyOut,
                        deadline=deadline,
                    )
                )
                c_ms = int((time.perf_counter() - t_c0) * 1000)
                steps.append(StepTiming("llm", "classify", "ok", c_ms))
                model_calls += 1
                u = c_res.usage
                in_tok += u.input
                out_tok += u.output
                cr_tok += u.cache_read
                cw_tok += u.cache_write
                cost += llm_cost_micro(c_res.served_by.provider, c_res.served_by.model, u)
                served.append(f"{c_res.served_by.provider}:{c_res.served_by.model}")
                if isinstance(c_res.parsed, ClassifyOut):
                    intents = [i for i in c_res.parsed.intents if i in tpl.intents] or ["other"]

                if set(intents) & set(tpl.handoff_intents):
                    run_status = "handoff_suggested"
                    draft_needs_human = True
                    draft_reason = "handoff"
                else:
                    t_d0 = time.perf_counter()
                    d_res = await llm.complete(
                        LLMRequest(
                            route=tpl.routes.draft,
                            system_blocks=(
                                SAFETY + "\n" + DRAFT,
                                tpl.instructions.replace("{shop_name}", task["shop"]),
                                k_block,
                                reply_policy_block(
                                    locale=loc_dec.locale,
                                    catalog_locale="vi",
                                    currency="VND",
                                ),
                            ),
                            turns=(Turn(role="user", text=transcript),),
                            output_schema=DraftOut,
                            deadline=deadline,
                        )
                    )
                    d_ms = int((time.perf_counter() - t_d0) * 1000)
                    steps.append(StepTiming("llm", "llm", "ok", d_ms))
                    model_calls += 1
                    u2 = d_res.usage
                    in_tok += u2.input
                    out_tok += u2.output
                    cr_tok += u2.cache_read
                    cw_tok += u2.cache_write
                    cost += llm_cost_micro(d_res.served_by.provider, d_res.served_by.model, u2)
                    served.append(f"{d_res.served_by.provider}:{d_res.served_by.model}")
                    if isinstance(d_res.parsed, DraftOut):
                        out_obj = d_res.parsed
                        draft_text = out_obj.reply.strip() or None
                        draft_needs_human = out_obj.needs_human
                        draft_reason = out_obj.reason
                        if draft_text is not None or not draft_needs_human:
                            problems = validate_draft(
                                out_obj,
                                valid_sources=valid_sources,
                                known_amounts=extract_amounts(k_block, currency="VND"),
                                known_urls=frozenset(),
                                currency="VND",
                                locale=loc_dec.locale,
                            )
                            validate_problems = problems
                            grounded = not problems
                            steps.append(
                                StepTiming(
                                    "validate",
                                    "draft",
                                    "ok" if grounded else "ungrounded",
                                    0,
                                    {"problems": problems},
                                )
                            )
                        if draft_needs_human:
                            run_status = "handoff_suggested"
            except Exception as exc:
                run_status = "failed"
                error_code = type(exc).__name__.lower()
                steps.append(StepTiming("llm", "error", error_code, 0))
        else:
            steps.append(StepTiming("rule", "router", "no_match", 0))
            model_calls = 2
            in_tok = proj_classify_usage.input + proj_draft_usage.input
            out_tok = proj_classify_usage.output + proj_draft_usage.output
            cr_tok = proj_classify_usage.cache_read + proj_draft_usage.cache_read
            cost = proj_turn_cost
            served = [f"{proj_provider}:{proj_model}", f"{proj_provider}:{proj_model}"]
            draft_needs_human = False

    agent_ms = (time.perf_counter() - t_ag0) * 1000.0
    total_ms = ingest_ms + policy_ms + agent_ms

    outcome = Outcome(
        run_status=run_status,
        skip_reason=skip_reason,
        intents=intents,
        tools=[],
        draft_text=draft_text,
        draft_sources=[],
        grounded=grounded,
        draft_needs_human=draft_needs_human,
        draft_reason=draft_reason or ("handoff" if ticket else None),
        handling=handling,
        ticket=ticket,
        situation=None,
        latency_ms=int(total_ms),
        cost_micro=cost,
        served_by=served,
        error_code=error_code,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cache_read_tokens=cr_tok,
        cache_write_tokens=cw_tok,
    )
    expected = task.get("expected", {})
    task_score = score(expected, outcome) if expected else None

    return PipelineTrace(
        task_id=str(task["id"]),
        shop=str(task["shop"]),
        category=str(task["category"]),
        locale=str(task.get("locale", "vi")),
        expected_needs_human=bool(expected.get("needs_human", False)),
        stages=StageTimings(
            ingest_ms=round(ingest_ms, 3),
            policy_ms=round(policy_ms, 3),
            agent_ms=round(agent_ms, 3),
            autopilot_ms=0.0,
            total_ms=round(total_ms, 3),
        ),
        steps=tuple(steps),
        run_status=run_status,
        skip_reason=skip_reason,
        error_code=error_code,
        locale_resolved=loc_dec.locale,
        locale_source=loc_dec.source,
        handling=handling,
        ticket=ticket,
        knowledge_items=k_items,
        history_turns=len(task.get("history", ())),
        model_calls=model_calls,
        input_tokens=in_tok,
        output_tokens=out_tok,
        cache_read_tokens=cr_tok,
        cache_write_tokens=cw_tok,
        cost_micro=cost,
        served_by=tuple(served),
        grounded=grounded,
        validate_problems=tuple(validate_problems),
        scores=dataclasses.asdict(task_score) if task_score is not None else {},
    )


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
    ap.add_argument(
        "--dataset",
        choices=("sim_shop", "bitext"),
        default="sim_shop",
        help="dataset source: local sim_shop (595 tasks) or public HuggingFace bitext",
    )
    ap.add_argument(
        "--limit", type=int, default=None, help="max tasks to load (for bitext/sim_shop)"
    )
    ap.add_argument("--offset", type=int, default=0, help="row offset for public datasets")
    ap.add_argument(
        "--offline-pipeline",
        action="store_true",
        help="run real domain pipeline stages (locale, handoff, rules, cost projection) without DB",
    )
    ap.add_argument(
        "--live-llm",
        action="store_true",
        help="with --offline-pipeline, call the real configured LLM (CLASSIFY + DRAFT + validate)",
    )
    ap.add_argument("--env-file", help="optional .env path for loading LLM credentials")
    ap.add_argument(
        "--model",
        help="override LLM model for --live-llm (e.g. claude-sonnet-4-6, claude-haiku-5-5)",
    )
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
    elif args.offline_pipeline:
        traces, etl_audits, wall_clock_s, mode = asyncio.run(_execute_offline_pipeline(args))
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
