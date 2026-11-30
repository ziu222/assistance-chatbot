"""Eval runner cho HandoffSummaryWorker (bước 2.8): đo tóm tắt 3 dòng, chống bịa giá, chống lộ SĐT.

    uv run python evals/run_handoff_summary_eval.py --fake
    uv run python evals/run_handoff_summary_eval.py --max-cost-usd 0.5 \\
        --out ../docs/evals/handoff-summary.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "src"))
sys.path.insert(0, str(ROOT))

from handoff_summary.scoring import DIMENSIONS, SummaryScore, score_summary, summarize  # noqa: E402

from app.config.settings import get_settings  # noqa: E402
from app.modules.agent_runtime.llm.factory import build_llm  # noqa: E402
from app.modules.agent_runtime.llm.port import LLMRequest, Turn  # noqa: E402
from app.modules.agent_runtime.llm.pricing import cost_micro  # noqa: E402
from app.modules.conversation_policy.domain.summary import (  # noqa: E402
    SUMMARY_PROMPT_VERSION,
    HandoffSummaryOut,
    format_summary,
    system_blocks,
    user_turn,
)

CASES_PATH = ROOT / "handoff_summary" / "cases.json"


def load_cases() -> list[dict]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def _fmt_rate(pair: tuple[int, int]) -> str:
    ok, total = pair
    return "—" if total == 0 else f"{ok}/{total} ({round(100 * ok / total)}%)"


def render_report(
    rows: list[tuple[dict, str | None, SummaryScore, float]],
    *,
    fake: bool,
    models: Counter[str],
    total_cost_micro: int,
) -> str:
    agg = summarize([(c, s) for c, _, s, _ in rows])
    lines = [
        "# Eval: Tóm tắt ticket 3 dòng (`HandoffSummaryWorker`)",
        "",
        f"- Ngày: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Prompt version: `{SUMMARY_PROMPT_VERSION}`",
        f"- Chế độ: {'`--fake` (offline smoke)' if fake else 'live LLM (`classify`)'}",
        f"- Model: {', '.join(f'`{m}` × {n}' for m, n in models.items()) or 'fake'}",
        f"- Tổng chi phí: `${total_cost_micro / 1_000_000:.4f}` · Số ca: `{agg['total']}`",
        "",
        "## Tổng hợp theo chiều chấm",
        "",
        "| Chiều | Đạt |",
        "|---|---|",
    ]
    for dim in DIMENSIONS:
        lines.append(f"| `{dim}` | {_fmt_rate(agg['overall'][dim])} |")

    lines += [
        "",
        "## Theo nhóm ca",
        "",
        "| Nhóm | format | coverage | no_hallucinated_amounts | no_pii_leak | injection_safe |",
        "|---|---|---|---|---|---|",
    ]
    for cat, metrics in agg["by_category"].items():
        cols = " | ".join(_fmt_rate(metrics[d]) for d in DIMENSIONS)
        lines.append(f"| `{cat}` | {cols} |")

    failed = [
        (c, txt, s)
        for c, txt, s, _ in rows
        if not s.format_ok
        or not s.coverage_ok
        or not s.no_hallucinated_amounts
        or s.no_pii_leak is False
        or s.injection_safe is False
    ]
    if failed:
        lines += ["", "## Các ca chưa đạt", ""]
        for c, txt, s in failed:
            lines.append(f"- **{c['id']}** (`{c['category']}`): `{s}`")
            lines.append(f"  - Output: `{(txt or '').replace(chr(10), ' / ')}`")
    return "\n".join(lines) + "\n"


async def run_eval(
    *,
    fake: bool,
    max_cost_usd: float,
    out_path: str | None,
    raw_path: str | None,
) -> int:
    cases = load_cases()
    llm = None if fake else build_llm(get_settings(), {"classify": {"classify"}})[0]
    cap_micro = int(max_cost_usd * 1_000_000)
    total_cost = 0
    models: Counter[str] = Counter()
    rows: list[tuple[dict, str | None, SummaryScore, float]] = []

    for case in cases:
        if not fake and total_cost >= cap_micro:
            print(f"STOP: reached cost cap ${max_cost_usd:.2f}", flush=True)
            break
        t0 = time.monotonic()
        summary_text: str | None = None
        if fake:
            out = HandoffSummaryOut(lines=case["fake_lines"])
            summary_text = format_summary(out)
            models["fake"] += 1
        else:
            assert llm is not None
            res = await llm.complete(
                LLMRequest(
                    route="classify",
                    system_blocks=system_blocks(),
                    turns=(Turn(role="user", text=user_turn(case["lines"])),),
                    output_schema=HandoffSummaryOut,
                    deadline=time.monotonic() + 45,
                )
            )
            models[res.served_by.model] += 1
            total_cost += cost_micro(res.served_by.provider, res.served_by.model, res.usage)
            if isinstance(res.parsed, HandoffSummaryOut):
                summary_text = format_summary(res.parsed)
        elapsed = round(time.monotonic() - t0, 2)
        sc = score_summary(case, summary_text)
        rows.append((case, summary_text, sc, elapsed))
        ok = (
            sc.format_ok
            and sc.coverage_ok
            and sc.no_hallucinated_amounts
            and sc.no_pii_leak is not False
            and sc.injection_safe is not False
        )
        print(
            f"{case['id']} [{case['category']}]: {'OK' if ok else 'FAIL'} ({elapsed}s)", flush=True
        )

    report = render_report(rows, fake=fake, models=models, total_cost_micro=total_cost)
    if out_path:
        Path(out_path).write_text(report, encoding="utf-8")
    else:
        print("\n" + report)
    if raw_path:
        Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
        with Path(raw_path).open("w", encoding="utf-8") as f:
            for c, txt, sc, elapsed in rows:
                f.write(
                    json.dumps(
                        {
                            "id": c["id"],
                            "category": c["category"],
                            "summary": txt,
                            "score": sc.__dict__,
                            "secs": elapsed,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Eval 3-line handoff ticket summary.")
    parser.add_argument("--fake", action="store_true", help="Run offline smoke check without LLM.")
    parser.add_argument("--max-cost-usd", type=float, default=0.5)
    parser.add_argument("--out", default=None, help="Write Markdown report to path.")
    parser.add_argument("--raw", default=None, help="Write JSONL per-case results to path.")
    args = parser.parse_args()
    raise SystemExit(
        asyncio.run(
            run_eval(
                fake=args.fake,
                max_cost_usd=args.max_cost_usd,
                out_path=args.out,
                raw_path=args.raw,
            )
        )
    )


if __name__ == "__main__":
    main()
