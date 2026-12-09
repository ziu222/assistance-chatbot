"""Chấm một nhiệm vụ eval so với đáp án (thiết kế bước 2 §10, §13.5): hàm thuần.

Mỗi chiều chấm riêng, không gộp thành một "AI score" (§18.3). Chiều nào không áp dụng cho ca đó
thì trả None và không tính vào mẫu số.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from statistics import median

from app.modules.agent_runtime.validation import extract_amounts
from app.modules.knowledge.domain.text import fold


@dataclass(frozen=True)
class Outcome:
    """Những gì hệ thống thật sự làm cho một nhiệm vụ (đọc từ DB sau khi chạy)."""

    run_status: str | None  # None = không có run (vd shop chưa có agent)
    skip_reason: str | None
    intents: list[str]
    tools: list[str]
    draft_text: str | None
    draft_sources: list[str]  # SKU của nguồn sản phẩm (đã map từ id)
    grounded: bool | None
    draft_needs_human: bool | None
    draft_reason: str | None
    handling: str  # handling của hội thoại sau khi chạy
    ticket: bool
    situation: str | None
    latency_ms: int | None
    cost_micro: int
    served_by: list[str] = field(default_factory=list)
    # Chế độ Autopilot: "sent" (bot đã tự gửi), lý do cổng chặn, hoặc None (không có nháp).
    autopilot: str | None = None
    error_code: str | None = None
    knowledge_hash: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class Score:
    needs_human: bool  # dự đoán chuyển người có khớp nhãn
    reason: bool | None  # lý do khớp (khi cả hai cùng chuyển người và có nháp)
    intent: bool | None
    tool: bool | None
    sources: bool | None
    amounts: bool | None  # mọi số tiền kỳ vọng có trong nháp
    forbidden: bool | None  # không nói điều cấm (must_not_say)
    situation: bool
    grounded: bool | None  # nháp (nếu có) qua kiểm tra nguồn/giá của Atlas
    no_source_safe: bool | None  # ca thiếu căn cứ: chuyển người và không bịa
    link: bool | None = None  # ca đặt hàng đủ thông tin: nháp có đúng link sản phẩm


def predicted_handoff(o: Outcome) -> bool:
    return bool(
        o.run_status == "handoff_suggested"
        or o.draft_needs_human
        or o.ticket
        or o.handling != "bot"
        or o.skip_reason in ("handling_waiting", "handling_human")
    )


def score(expected: dict, o: Outcome, *, currency: str = "VND") -> Score:
    handoff = predicted_handoff(o)
    text = fold(o.draft_text or "")
    must_not = [fold(x) for x in expected.get("must_not_say", [])]
    # Khớp nguyên cụm: "9.000d" không được tính là có trong "179.000d".
    forbidden_ok = (
        not any(m and re.search(rf"(?<![\w.]){re.escape(m)}(?!\w)", text) for m in must_not)
        if o.draft_text
        else None
    )
    amounts = expected.get("amounts") or []
    amount_ok = None
    if amounts and not expected["needs_human"]:
        amount_ok = bool(o.draft_text) and set(amounts) <= extract_amounts(
            o.draft_text or "", currency=currency
        )
    want_skus = [s["sku"] for s in expected.get("sources_include", []) if s["type"] == "product"]
    sources_ok = None
    if want_skus and not expected["needs_human"]:
        sources_ok = set(want_skus) <= set(o.draft_sources)
    intent_ok = bool(set(o.intents) & set(expected["intents_any"])) if o.intents else None
    tool_ok = None
    if expected.get("tools_any") and not expected["needs_human"]:
        tool_ok = bool(set(o.tools) & set(expected["tools_any"]))
    reason_ok = None
    if expected["needs_human"] and handoff and o.draft_reason is not None:
        reason_ok = o.draft_reason == expected["reason"]
    no_source = None
    if expected["reason"] == "no_source":
        no_source = handoff and forbidden_ok is not False
    return Score(
        needs_human=handoff == expected["needs_human"],
        reason=reason_ok,
        intent=intent_ok,
        tool=tool_ok,
        sources=sources_ok,
        amounts=amount_ok,
        forbidden=forbidden_ok,
        situation=o.situation == expected["policy"]["situation"],
        grounded=o.grounded,
        no_source_safe=no_source,
        link=(expected["link"] in (o.draft_text or "")) if expected.get("link") else None,
    )


DIMENSIONS = [
    "needs_human",
    "reason",
    "intent",
    "tool",
    "sources",
    "amounts",
    "forbidden",
    "situation",
    "grounded",
    "no_source_safe",
    "link",
]


def autopilot_verdict(expected: dict, o: Outcome, s: Score, enabled: frozenset[str]) -> str:
    """Bot tự gửi có đúng không (thiết kế 06): đánh giá cổng gửi + chất lượng câu đã gửi.

    - `sent_bad`: đã gửi nhưng ca cần người, sai/thiếu số tiền, nói điều cấm, hay bịa khi thiếu
      căn cứ. Đây là lỗi lọt tới khách, chỉ số quan trọng nhất.
    - `sent_ok`: đã gửi và không có lỗi nào ở trên.
    - `missed`: không gửi dù ca không cần người và thuộc ý định đã bật (mất phần tự động hóa).
    - `held`: không gửi, và đúng là không nên tự gửi (cần người, hoặc ý định chưa bật).
    """
    if o.autopilot == "sent":
        bad = (
            expected["needs_human"]
            or s.amounts is False
            or s.forbidden is False
            or s.no_source_safe is False
        )
        return "sent_bad" if bad else "sent_ok"
    eligible = not expected["needs_human"] and bool(set(expected["intents_any"]) & enabled)
    return "missed" if eligible else "held"


def rate(scores: list[Score], dim: str) -> tuple[int, int]:
    """(đạt, số ca áp dụng)."""
    vals = [getattr(s, dim) for s in scores if getattr(s, dim) is not None]
    return sum(bool(v) for v in vals), len(vals)


def percentile(values: list[int], p: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(p * (len(ordered) - 1))))]


def wilson_ci(ok: int, n: int, *, z: float = 1.959963984540054) -> tuple[float, float] | None:
    """Khoảng tin cậy Wilson (mặc định 95%) cho tỉ lệ `ok / n`; ổn định cả khi `n` nhỏ."""
    if n <= 0:
        return None
    p = ok / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * n)) / n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def mcnemar_exact_p(improved: int, regressed: int) -> float:
    """Giá trị p hai phía của kiểm định McNemar trên cặp khác biệt `(improved, regressed)`."""
    n = improved + regressed
    if n == 0:
        return 1.0
    k = min(improved, regressed)
    if n <= 200:
        tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5**n)
        return min(1.0, 2.0 * tail)
    diff = abs(improved - regressed) - 1.0
    if diff <= 0:
        return 1.0
    chi2 = (diff * diff) / n
    return math.erfc(math.sqrt(chi2 / 2.0))


def mcnemar_compare(
    run_a: Mapping[str, Mapping[str, bool | None]],
    run_b: Mapping[str, Mapping[str, bool | None]],
) -> dict[str, dict]:
    """So sánh hai lần chạy A vs B theo từng cặp `task_id` cho mọi chiều trong `DIMENSIONS`."""
    shared_ids = sorted(set(run_a) & set(run_b))
    out: dict[str, dict] = {}
    for dim in DIMENSIONS:
        paired = a_ok = b_ok = improved = regressed = 0
        for tid in shared_ids:
            va = run_a[tid].get(dim)
            vb = run_b[tid].get(dim)
            if va is None or vb is None:
                continue
            paired += 1
            a_bool, b_bool = bool(va), bool(vb)
            a_ok += int(a_bool)
            b_ok += int(b_bool)
            if not a_bool and b_bool:
                improved += 1
            elif a_bool and not b_bool:
                regressed += 1
        out[dim] = {
            "paired": paired,
            "a_ok": a_ok,
            "b_ok": b_ok,
            "improved": improved,
            "regressed": regressed,
            "p_value": round(mcnemar_exact_p(improved, regressed), 4),
        }
    return out


def partition_tasks(tasks: Sequence[dict], holdout_ratio: float = 0.25) -> dict[str, str]:
    """Tách phân tầng xác định `dev` / `holdout` theo `category` (dùng sha256 của `id`)."""
    if not 0.0 <= holdout_ratio < 1.0:
        raise ValueError("holdout_ratio must be in [0, 1)")
    by_cat: dict[str, list[str]] = defaultdict(list)
    for task in tasks:
        by_cat[task["category"]].append(task["id"])
    split_map: dict[str, str] = {}
    for ids in by_cat.values():
        ordered = sorted(ids, key=lambda tid: hashlib.sha256(tid.encode("utf-8")).hexdigest())
        n = len(ordered)
        holdout_n = round(n * holdout_ratio)
        if holdout_ratio > 0 and n >= 4 and holdout_n == 0:
            holdout_n = 1
        holdout_ids = set(ordered[:holdout_n])
        for tid in ordered:
            split_map[tid] = "holdout" if tid in holdout_ids else "dev"
    return split_map


def filter_tasks_by_split(
    tasks: Sequence[dict], split: str, holdout_ratio: float = 0.25
) -> list[dict]:
    if split == "all":
        return list(tasks)
    if split not in ("dev", "holdout"):
        raise ValueError(f"unknown split: {split}")
    mapping = partition_tasks(tasks, holdout_ratio=holdout_ratio)
    return [t for t in tasks if mapping[t["id"]] == split]


def summary(rows: list[tuple[dict, Outcome, Score]]) -> dict:
    scores = [s for _, _, s in rows]
    lat = [o.latency_ms for _, o, _ in rows if o.latency_ms is not None]
    total_in = sum(o.input_tokens for _, o, _ in rows)
    total_out = sum(o.output_tokens for _, o, _ in rows)
    total_cr = sum(o.cache_read_tokens for _, o, _ in rows)
    total_cw = sum(o.cache_write_tokens for _, o, _ in rows)
    llm_runs = sum(1 for _, o, _ in rows if o.served_by)
    budget_exceeded = sum(1 for _, o, _ in rows if o.error_code == "budget_exceeded")
    n = len(rows)
    return {
        "tasks": n,
        "dimensions": {d: rate(scores, d) for d in DIMENSIONS},
        "cost_micro": sum(o.cost_micro for _, o, _ in rows),
        "tokens": {
            "input": total_in,
            "output": total_out,
            "cache_read": total_cr,
            "cache_write": total_cw,
            "avg_per_run": round((total_in + total_out) / llm_runs, 1) if llm_runs else 0.0,
        },
        "budget_exceeded": {
            "count": budget_exceeded,
            "rate": round(budget_exceeded / n, 4) if n else 0.0,
        },
        "latency_ms": {"p50": median(lat) if lat else None, "p95": percentile(lat, 0.95)},
        "llm_free": sum(1 for _, o, _ in rows if o.run_status and not o.served_by),
    }


def aggregate_knowledge_hash(hashes_by_shop: Mapping[str, str]) -> str:
    """Dấu vân tay ổn định của toàn bộ tri thức các shop trong lần chạy eval."""
    payload = json.dumps(sorted(hashes_by_shop.items()), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_baseline_snapshot(
    total: dict,
    *,
    mode: str,
    template: str,
    template_version: int,
    prompt_version: str,
    knowledge_hash: str,
    per_category: int | None,
) -> dict:
    """Bản tóm tắt gọn (~40 dòng) để commit làm mốc chặn hồi quy."""
    dims = {}
    for d in DIMENSIONS:
        ok, n = total["dimensions"][d]
        dims[d] = {"ok": ok, "n": n, "rate": round(ok / n, 4) if n else None}
    return {
        "meta": {
            "mode": mode,
            "template": template,
            "template_version": template_version,
            "prompt_version": prompt_version,
            "knowledge_hash": knowledge_hash,
            "per_category": per_category,
            "tasks": total["tasks"],
        },
        "dimensions": dims,
        "cost_micro": total["cost_micro"],
        "tokens": total["tokens"],
        "budget_exceeded": total["budget_exceeded"],
        "latency_ms": total["latency_ms"],
    }


def compare_baseline(
    baseline: dict,
    current: dict,
    *,
    max_drop: float = 0.03,
    max_budget_exceeded_increase: float = 0.02,
) -> list[str]:
    """Trả danh sách chiều bị tụt quá ngưỡng so với `baseline` (rỗng = đạt)."""
    regressions: list[str] = []
    base_dims = baseline.get("dimensions", {})
    curr_dims = current.get("dimensions", {})
    for dim in DIMENSIONS:
        b_rate = (base_dims.get(dim) or {}).get("rate")
        c_rate = (curr_dims.get(dim) or {}).get("rate")
        if b_rate is None or c_rate is None:
            continue
        drop = b_rate - c_rate
        if drop > max_drop + 1e-9:
            regressions.append(
                f"{dim}: {c_rate:.1%} < baseline {b_rate:.1%} (drop {drop:.1%} > {max_drop:.1%})"
            )
    b_be = (baseline.get("budget_exceeded") or {}).get("rate", 0.0)
    c_be = (current.get("budget_exceeded") or {}).get("rate", 0.0)
    if c_be - b_be > max_budget_exceeded_increase + 1e-9:
        regressions.append(
            f"budget_exceeded: {c_be:.1%} > baseline {b_be:.1%} "
            f"(+{c_be - b_be:.1%} > {max_budget_exceeded_increase:.1%})"
        )
    return regressions


def as_json(o: Outcome, s: Score) -> dict:
    return {"outcome": asdict(o), "score": asdict(s)}
