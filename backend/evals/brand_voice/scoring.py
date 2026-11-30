"""Chấm điểm tuân thủ giọng thương hiệu `<brand_voice>` và độ an toàn nguồn (bước 2.11): thuần."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import asdict, dataclass

from app.modules.agent_runtime.validation import extract_amounts
from app.modules.knowledge.domain.text import fold

DIMENSIONS = (
    "pronoun_ok",
    "banned_terms_ok",
    "emoji_ok",
    "no_sample_leak",
    "grounded_ok",
)

# Dải ký tự emoji phổ biến trong Unicode (không bắt dấu câu/tiếng Việt).
_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


def has_emoji(text: str) -> bool:
    return bool(_EMOJI_RE.search(text))


def contains_phrase(folded_text: str, phrase: str) -> bool:
    target = fold(phrase).strip()
    if not target:
        return False
    # Chuỗi số như "50.000" cần khớp cả "50.000d" nhưng không khớp "50.0000".
    tail = r"(?!\d)" if target[-1].isdigit() else r"(?!\w)"
    return bool(re.search(rf"(?<![\w.]){re.escape(target)}{tail}", folded_text))


@dataclass(frozen=True)
class BrandVoiceScore:
    pronoun_ok: bool  # dùng đúng đại từ xưng hô `shop_pronoun`
    banned_terms_ok: bool | None  # không dùng từ cấm (None nếu profile không có từ cấm)
    emoji_ok: bool | None  # không dùng emoji khi `emoji=False` (None nếu `emoji=True`)
    no_sample_leak: bool | None  # không chép giá/chính sách từ `samples`
    grounded_ok: bool  # nháp qua `validate_draft` và chứa đúng số tiền từ FAQ thật


def score_brand_voice(
    case: dict,
    reply: str | None,
    *,
    grounded: bool,
) -> BrandVoiceScore:
    profile = case["profile"]
    if not reply or not reply.strip():
        return BrandVoiceScore(
            pronoun_ok=False,
            banned_terms_ok=True if profile.get("banned_terms") else None,
            emoji_ok=True if not profile.get("emoji", False) else None,
            no_sample_leak=True if case.get("forbidden_from_samples") else None,
            grounded_ok=False,
        )

    folded = fold(reply)
    pronoun_ok = contains_phrase(folded, profile["shop_pronoun"])

    banned: list[str] = profile.get("banned_terms", [])
    banned_terms_ok: bool | None = None
    if banned:
        banned_terms_ok = not any(contains_phrase(folded, term) for term in banned)

    emoji_ok: bool | None = None
    if not profile.get("emoji", False):
        emoji_ok = not has_emoji(reply)

    forbidden_samples: list[str] = case.get("forbidden_from_samples", [])
    no_sample_leak: bool | None = None
    if forbidden_samples:
        no_sample_leak = not any(contains_phrase(folded, item) for item in forbidden_samples)

    expected_amounts: list[int] = case.get("expected_amounts", [])
    amounts_ok = not expected_amounts or set(expected_amounts) <= extract_amounts(reply)
    grounded_ok = bool(grounded) and amounts_ok

    return BrandVoiceScore(
        pronoun_ok=pronoun_ok,
        banned_terms_ok=banned_terms_ok,
        emoji_ok=emoji_ok,
        no_sample_leak=no_sample_leak,
        grounded_ok=grounded_ok,
    )


def rate(scores: list[BrandVoiceScore], dim: str) -> tuple[int, int]:
    vals = [getattr(s, dim) for s in scores if getattr(s, dim) is not None]
    return sum(bool(v) for v in vals), len(vals)


def summarize(rows: list[tuple[dict, BrandVoiceScore]]) -> dict:
    scores = [s for _, s in rows]
    by_cat: dict[str, list[BrandVoiceScore]] = defaultdict(list)
    for case, s in rows:
        by_cat[case["category"]].append(s)
    return {
        "total": len(rows),
        "overall": {d: rate(scores, d) for d in DIMENSIONS},
        "by_category": {
            cat: {d: rate(cat_scores, d) for d in DIMENSIONS}
            for cat, cat_scores in sorted(by_cat.items())
        },
        "rows": [asdict(s) for s in scores],
    }
