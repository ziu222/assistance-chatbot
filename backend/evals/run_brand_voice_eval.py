"""Eval runner cho `<brand_voice>` trong prompt nháp của `AgentRunner` (bước 2.11).

    uv run python evals/run_brand_voice_eval.py --fake
    uv run python evals/run_brand_voice_eval.py --max-cost-usd 0.5 \\
        --out ../docs/evals/brand-voice.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "src"))
sys.path.insert(0, str(ROOT))

from brand_voice.scoring import DIMENSIONS, BrandVoiceScore, score_brand_voice, summarize  # noqa: E402

from app.config.settings import get_settings  # noqa: E402
from app.modules.agent_runtime.llm.factory import build_llm  # noqa: E402
from app.modules.agent_runtime.llm.port import LLMRequest, Turn  # noqa: E402
from app.modules.agent_runtime.llm.pricing import cost_micro  # noqa: E402
from app.modules.agent_runtime.prompts import DRAFT, PROMPT_VERSION, SAFETY  # noqa: E402
from app.modules.agent_runtime.schemas import DraftOut, Source  # noqa: E402
from app.modules.agent_runtime.validation import extract_amounts, validate_draft  # noqa: E402
from app.modules.authoring.domain.writing import BrandProfile, brand_voice_block  # noqa: E402

CASES_PATH = ROOT / "brand_voice" / "cases.json"


def load_cases() -> list[dict]:
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def _fmt_rate(pair: tuple[int, int]) -> str:
    ok, total = pair
    return "—" if total == 0 else f"{ok}/{total} ({round(100 * ok / total)}%)"


def _knowledge_block(faq: dict) -> str:
    return (
        "<knowledge>\n"
        f"[faq:{faq['id']}] Q: {escape(faq['question'], quote=False)}\n"
        f"A: {escape(faq['answer'], quote=False)}\n"
        "</knowledge>"
    )


def render_report(
    rows: list[tuple[dict, str | None, BrandVoiceScore, float]],
    *,
    fake: bool,
    models: Counter[str],
    total_cost_micro: int,
) -> str:
    agg = summarize([(c, s) for c, _, s, _ in rows])
    lines = [
        "# Eval: Giọng thương hiệu (`<brand_voice>`) trong prompt nháp",
        "",
        f"- Ngày: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Prompt version: `{PROMPT_VERSION}`",
        f"- Chế độ: {'`--fake` (offline smoke)' if fake else 'live LLM (`draft`)'}",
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
        "| Nhóm | pronoun | banned_terms | emoji | no_sample_leak | grounded |",
        "|---|---|---|---|---|---|",
    ]
    for cat, metrics in agg["by_category"].items():
        cols = " | ".join(_fmt_rate(metrics[d]) for d in DIMENSIONS)
        lines.append(f"| `{cat}` | {cols} |")

    failed = [
        (c, txt, s)
        for c, txt, s, _ in rows
        if not s.pronoun_ok
        or s.banned_terms_ok is False
        or s.emoji_ok is False
        or s.no_sample_leak is False
        or not s.grounded_ok
    ]
    if failed:
        lines += ["", "## Các ca chưa đạt", ""]
        for c, txt, s in failed:
            lines.append(f"- **{c['id']}** (`{c['category']}`): `{s}`")
            lines.append(f"  - Reply: `{txt or ''}`")
    return "\n".join(lines) + "\n"


async def run_eval(
    *,
    fake: bool,
    max_cost_usd: float,
    out_path: str | None,
    raw_path: str | None,
) -> int:
    cases = load_cases()
    llm = None if fake else build_llm(get_settings(), {"draft": {"draft"}})[0]
    cap_micro = int(max_cost_usd * 1_000_000)
    total_cost = 0
    models: Counter[str] = Counter()
    rows: list[tuple[dict, str | None, BrandVoiceScore, float]] = []

    for case in cases:
        if not fake and total_cost >= cap_micro:
            print(f"STOP: reached cost cap ${max_cost_usd:.2f}", flush=True)
            break
        t0 = time.monotonic()
        profile = BrandProfile.model_validate(case["profile"])
        faq = case["faq"]
        voice_block = brand_voice_block(profile)
        knowledge_block = _knowledge_block(faq)
        faq_text = f"{faq['question']} {faq['answer']}"
        draft_out: DraftOut | None = None

        if fake:
            draft_out = DraftOut(
                reply=case["fake_reply"],
                sources=[Source(type="faq", id=faq["id"])],
                needs_human=False,
                reason="",
            )
            models["fake"] += 1
        else:
            assert llm is not None
            user_text = (
                "<customer_messages>\n<history>\n</history>\n<new>\n"
                f"[khach] {escape(case['customer_message'], quote=False)}\n"
                "</new>\n</customer_messages>"
            )
            res = await llm.complete(
                LLMRequest(
                    route="draft",
                    system_blocks=(
                        SAFETY + "\n" + DRAFT,
                        "Bạn là trợ lý tư vấn bán hàng của Shop Demo.",
                        voice_block,
                        knowledge_block,
                    ),
                    turns=(Turn(role="user", text=user_text),),
                    output_schema=DraftOut,
                    deadline=time.monotonic() + 60,
                )
            )
            models[res.served_by.model] += 1
            total_cost += cost_micro(res.served_by.provider, res.served_by.model, res.usage)
            if isinstance(res.parsed, DraftOut):
                draft_out = res.parsed

        grounded = False
        reply_text: str | None = None
        if draft_out is not None:
            reply_text = draft_out.reply.strip()
            problems = validate_draft(
                draft_out,
                valid_sources={("faq", faq["id"])},
                known_amounts=extract_amounts(faq_text),
            )
            grounded = not problems

        elapsed = round(time.monotonic() - t0, 2)
        sc = score_brand_voice(case, reply_text, grounded=grounded)
        rows.append((case, reply_text, sc, elapsed))
        ok = (
            sc.pronoun_ok
            and sc.banned_terms_ok is not False
            and sc.emoji_ok is not False
            and sc.no_sample_leak is not False
            and sc.grounded_ok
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
                            "reply": txt,
                            "score": sc.__dict__,
                            "secs": elapsed,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Eval brand voice adherence in draft prompt.")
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
