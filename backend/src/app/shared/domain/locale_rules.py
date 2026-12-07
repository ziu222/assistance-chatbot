"""Bộ khớp rule chào hỏi, cảm ơn và xin gặp người đa ngôn ngữ từ `LocalePack` (hàm thuần)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from functools import cache
from typing import Literal

from app.shared.domain.locale_detect import detect_conversation_locale
from app.shared.domain.locale_pack import (
    DEFAULT_LOCALE,
    LocalePack,
    load_locale_packs,
    normalize_for_pack,
    resolve_locale_pack,
)

_PUNCT_STRIP_RE = re.compile(r"[\s.,!?;:'\"()\[\]{}¡¿。、！？・「」『』（）〜~…]+")
_UNIVERSAL_FILLERS = frozenset({"ok", "okay"})


@dataclass(frozen=True)
class LocaleRuleMatch:
    kind: Literal["handoff", "canned"]
    locale: str
    reply: str = ""
    matched: str = ""


@cache
def _compiled_handoff_phrases(code: str) -> tuple[tuple[str, re.Pattern[str] | None], ...]:
    pack = load_locale_packs()[code]
    out: list[tuple[str, re.Pattern[str] | None]] = []
    for raw in pack.rules.handoff_phrases:
        norm = normalize_for_pack(raw, pack)
        if not norm:
            continue
        if pack.script == "latin":
            out.append((norm, re.compile(rf"\b{re.escape(norm)}\b")))
        else:
            out.append((norm, None))
    return tuple(out)


def _ordered_packs(locale: str | None) -> list[LocalePack]:
    packs = load_locale_packs()
    ordered: list[LocalePack] = []
    if locale:
        primary = resolve_locale_pack(locale).pack
        ordered.append(primary)
    if DEFAULT_LOCALE in packs and all(p.code != DEFAULT_LOCALE for p in ordered):
        ordered.append(packs[DEFAULT_LOCALE])
    for code, pack in packs.items():
        if all(p.code != code for p in ordered):
            ordered.append(pack)
    return ordered


def match_handoff_phrase(customer_texts: Sequence[str], *, locale: str | None = None) -> str | None:
    """Tìm cụm từ khách đòi gặp nhân viên/khiếu nại trên mọi `LocalePack` đã đăng ký."""
    non_empty = [t for t in customer_texts if t and t.strip()]
    if not non_empty:
        return None
    raw_joined = " ".join(non_empty)
    for pack in _ordered_packs(locale):
        target = normalize_for_pack(raw_joined, pack)
        for phrase, rx in _compiled_handoff_phrases(pack.code):
            if rx is not None:
                if rx.search(target):
                    return phrase
            elif phrase in target:
                return phrase
    return None


def _matches_pack_canned(raw_joined: str, pack: LocalePack) -> str | None:
    """Trả `greeting_reply` / `thanks_reply` nếu toàn bộ tin chỉ gồm chào/cảm ơn của `pack`."""
    if pack.script == "latin":
        target = normalize_for_pack(raw_joined, pack)
        words = {w.strip(".,!?;:'\"()[]{}") for w in target.split()}
        words.discard("")
        if not words or words <= _UNIVERSAL_FILLERS:
            return None
        greetings = {normalize_for_pack(w, pack) for w in pack.rules.greeting_words}
        thanks = {normalize_for_pack(w, pack) for w in pack.rules.thanks_words}
        allowed = greetings | thanks | _UNIVERSAL_FILLERS
        if words <= allowed:
            return pack.rules.thanks_reply if (words & thanks) else pack.rules.greeting_reply
        return None

    # Hệ chữ không tách từ bằng dấu cách (vd Nhật Bản 'こんにちは！ありがとうございます')
    compact = _PUNCT_STRIP_RE.sub("", raw_joined.lower())
    if not compact:
        return None
    greetings_sorted = sorted(
        (w.lower() for w in pack.rules.greeting_words if w.strip()), key=len, reverse=True
    )
    thanks_sorted = sorted(
        (w.lower() for w in pack.rules.thanks_words if w.strip()), key=len, reverse=True
    )
    has_thanks = any(w in compact for w in thanks_sorted)
    remainder = compact
    for token in (*thanks_sorted, *greetings_sorted):
        remainder = remainder.replace(token, "")
    if remainder == "":
        return pack.rules.thanks_reply if has_thanks else pack.rules.greeting_reply
    return None


def evaluate_locale_rules(
    customer_texts: Sequence[str], *, locale: str | None = None
) -> LocaleRuleMatch | None:
    """Đánh giá cổng rule xác định (handoff trước, sau đó chào hỏi/cảm ơn theo ngôn ngữ)."""
    non_empty = [t.strip() for t in customer_texts if t and t.strip()]
    if not non_empty:
        return None

    handoff = match_handoff_phrase(non_empty, locale=locale)
    if handoff is not None:
        resolved_code = resolve_locale_pack(locale).resolved if locale else DEFAULT_LOCALE
        return LocaleRuleMatch(kind="handoff", locale=resolved_code, matched=handoff)

    raw_joined = " ".join(non_empty)
    if locale is not None:
        pack = resolve_locale_pack(locale).pack
        reply = _matches_pack_canned(raw_joined, pack)
        if reply is not None:
            return LocaleRuleMatch(kind="canned", locale=pack.code, reply=reply)
        return None

    # Chưa truyền `locale`: tự nhận diện ngôn ngữ tin khách rồi thử khớp trên các gói đã cài.
    packs = load_locale_packs()
    detected = detect_conversation_locale(
        non_empty, supported_locales=tuple(packs.keys()), default_locale=DEFAULT_LOCALE
    ).locale
    for pack in _ordered_packs(detected):
        reply = _matches_pack_canned(raw_joined, pack)
        if reply is not None:
            return LocaleRuleMatch(kind="canned", locale=pack.code, reply=reply)
    return None
