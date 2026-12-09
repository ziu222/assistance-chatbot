"""Nhận diện ngôn ngữ hội thoại đa hệ chữ có độ trễ chống nhấp nháy (Hysteresis, ADR-0040).

Hàm thuần `< 0.5 ms`, không gọi mạng, không I/O:
1. Tôn trọng `staff_override` khi nhân viên đã ghim tay ngôn ngữ.
2. Nhận diện tức thì hệ chữ riêng (Nhật Kana, Hàn Hangul, Thái, Hán tự) và dấu tiếng Việt đặc trưng.
3. Giữ nguyên ngôn ngữ hiện tại trước các tin ngắn / trung tính (`"OK"`, `"XL"`, mã SKU, SĐT).
4. Chấm điểm từ vựng đặc trưng (`detection.markers`) cho chữ Latin không dấu với biên độ chống lật.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from typing import Literal

from app.shared.domain.locale_pack import (
    DEFAULT_LOCALE,
    load_locale_packs,
    primary_language_subtag,
)
from app.shared.domain.text import fold

LocaleSource = Literal["default", "widget_hint", "detected", "staff_override"]
Confidence = Literal["pinned", "high", "medium", "sticky"]

_URL_RE = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_SKU_RE = re.compile(r"\b[a-z]{1,5}[-_]\d{1,6}\b", re.IGNORECASE)
_VND_SYMBOL_RE = re.compile(r"\d\s*[đĐ](?![a-zA-Z\u00c0-\u024f\u1e00-\u1eff])")
_NON_LETTER_RE = re.compile(r"[^a-z\u00c0-\u024f\u1e00-\u1eff]+", re.IGNORECASE)

_VI_DISTINCT_CHARS = frozenset("ăâđêôơưĂÂĐÊÔƠƯ")
_VI_COMBINING_TONES = frozenset({"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"})

# Các từ ngắn trung tính xuất hiện ở mọi ngôn ngữ — không bao giờ dùng để lật ngôn ngữ đang có.
_NEUTRAL_SHORT_TOKENS = frozenset(
    {"ok", "okay", "oki", "okie", "k", "kk", "yes", "no", "xs", "s", "m", "l", "xl", "xxl", "2xl"}
)


@dataclass(frozen=True)
class LocaleDecision:
    locale: str
    source: LocaleSource
    changed: bool
    confidence: Confidence


def _count_scripts(text: str) -> dict[str, int]:
    counts = {"kana": 0, "hangul": 0, "thai": 0, "han": 0}
    for ch in text:
        cp = ord(ch)
        if 0x3040 <= cp <= 0x30FF or 0x31F0 <= cp <= 0x31FF:
            counts["kana"] += 1
        elif 0xAC00 <= cp <= 0xD7AF or 0x1100 <= cp <= 0x11FF or 0x3130 <= cp <= 0x318F:
            counts["hangul"] += 1
        elif 0x0E00 <= cp <= 0x0E7F:
            counts["thai"] += 1
        elif 0x4E00 <= cp <= 0x9FFF:
            counts["han"] += 1
    return counts


def _has_vietnamese_diacritics(text: str) -> bool:
    stripped = _VND_SYMBOL_RE.sub(" ", text)
    for ch in stripped:
        if ch in _VI_DISTINCT_CHARS or 0x1EA0 <= ord(ch) <= 0x1EF9:
            return True
    nfd = unicodedata.normalize("NFD", stripped)
    return any(ch in _VI_COMBINING_TONES for ch in nfd)


def _baseline_locale(
    *,
    current_locale: str | None,
    current_source: LocaleSource,
    widget_hint: str | None,
    supported: set[str],
    default_locale: str,
) -> tuple[str, LocaleSource]:
    cur = primary_language_subtag(current_locale)
    if cur and current_source in ("detected", "widget_hint", "staff_override"):
        return cur, current_source
    hint = primary_language_subtag(widget_hint)
    if hint and (not supported or hint in supported):
        return hint, "widget_hint"
    if cur:
        return cur, current_source
    return default_locale, "default"


def _score_latin_packs(folded_text: str) -> dict[str, int]:
    words = [w for w in folded_text.split() if w and w not in _NEUTRAL_SHORT_TOKENS]
    if not words:
        return {}
    word_set = set(words)
    bigrams = {f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)}

    scores: dict[str, int] = {}
    for code, pack in load_locale_packs().items():
        if pack.script != "latin":
            continue
        score = 0
        for marker in pack.detection.markers:
            m = fold(marker)
            if " " in m:
                if m in bigrams or m in folded_text:
                    score += 2
            elif m in word_set:
                score += 1
        # Từ chào/cảm ơn rõ nghĩa (bỏ qua từ 1 ký tự như 'a') đóng góp 1 điểm khi mở đầu hội thoại.
        for gw in (*pack.rules.greeting_words, *pack.rules.thanks_words):
            fg = fold(gw)
            if len(fg) >= 2 and fg not in _NEUTRAL_SHORT_TOKENS and fg in word_set:
                score += 1
        if score > 0:
            scores[code] = score
    return scores


def detect_conversation_locale(
    customer_texts: Sequence[str],
    *,
    current_locale: str | None = None,
    current_source: LocaleSource = "default",
    widget_hint: str | None = None,
    supported_locales: Collection[str] = (DEFAULT_LOCALE,),
    default_locale: str = DEFAULT_LOCALE,
) -> LocaleDecision:
    """Xác định ngôn ngữ hội thoại cho cụm tin mới của khách (có chống nhấp nháy)."""
    default_code = primary_language_subtag(default_locale) or DEFAULT_LOCALE
    supported = {
        primary_language_subtag(c) for c in supported_locales if primary_language_subtag(c)
    }

    # 1. Nhân viên đã ghim tay ngôn ngữ -> tuyệt đối không tự đổi.
    if current_source == "staff_override" and primary_language_subtag(current_locale):
        pinned = primary_language_subtag(current_locale)
        return LocaleDecision(
            locale=pinned, source="staff_override", changed=False, confidence="pinned"
        )

    base_locale, base_source = _baseline_locale(
        current_locale=current_locale,
        current_source=current_source,
        widget_hint=widget_hint,
        supported=supported,
        default_locale=default_code,
    )

    joined = " ".join(t.strip() for t in customer_texts if t and t.strip())
    if not joined:
        changed = primary_language_subtag(current_locale) != base_locale
        return LocaleDecision(
            locale=base_locale, source=base_source, changed=changed, confidence="sticky"
        )

    # 2. Kiểm tra hệ chữ viết không phải Latin (Nhật, Hàn, Thái, Hán).
    scripts = _count_scripts(joined)
    script_detected: str | None = None
    if scripts["kana"] >= 1:
        script_detected = "ja"
    elif scripts["hangul"] >= 2:
        script_detected = "ko"
    elif scripts["thai"] >= 2:
        script_detected = "th"
    elif scripts["han"] >= 2:
        script_detected = "ja" if ("ja" in supported and "zh" not in supported) else "zh"

    if script_detected is not None:
        return LocaleDecision(
            locale=script_detected,
            source="detected",
            changed=(primary_language_subtag(current_locale) != script_detected),
            confidence="high",
        )

    # 3. Dấu và chữ cái riêng của tiếng Việt.
    if _has_vietnamese_diacritics(joined):
        return LocaleDecision(
            locale="vi",
            source="detected",
            changed=(primary_language_subtag(current_locale) != "vi"),
            confidence="high",
        )

    # 4. Lọc URL, mã SKU, chữ số và ký tự không phải chữ để xét độ dài thực.
    cleaned = _SKU_RE.sub(" ", _URL_RE.sub(" ", joined))
    folded = fold(cleaned)
    tokens = [t for t in _NON_LETTER_RE.split(folded) if t]
    meaningful_tokens = [t for t in tokens if t not in _NEUTRAL_SHORT_TOKENS]
    alpha_len = sum(len(t) for t in meaningful_tokens)

    if not meaningful_tokens:
        changed = primary_language_subtag(current_locale) != base_locale
        return LocaleDecision(
            locale=base_locale, source=base_source, changed=changed, confidence="sticky"
        )

    # 5. Chấm điểm từ vựng Latin (tiếng Việt không dấu vs tiếng Anh / ngôn ngữ Latin khác).
    scores = _score_latin_packs(" ".join(meaningful_tokens))
    if not scores:
        changed = primary_language_subtag(current_locale) != base_locale
        return LocaleDecision(
            locale=base_locale, source=base_source, changed=changed, confidence="sticky"
        )

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0] != base_locale, kv[0]))
    best_code, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0

    # Ngôn ngữ đã xác lập ở lượt trước -> đòi hỏi biên độ >= 2 điểm & >= 6 chữ cái mới lật.
    if current_source == "detected" and primary_language_subtag(current_locale):
        established = primary_language_subtag(current_locale)
        established_score = scores.get(established, 0)
        if best_code != established and (
            alpha_len < 6 or best_score < 2 or (best_score - established_score) < 2
        ):
            return LocaleDecision(
                locale=established,
                source="detected",
                changed=False,
                confidence="sticky",
            )

    # Ở lượt đầu tiên: điểm ngôn ngữ cao nhất phải vượt rõ ngôn ngữ đứng thứ hai.
    if best_score <= second_score:
        changed = primary_language_subtag(current_locale) != base_locale
        return LocaleDecision(
            locale=base_locale, source=base_source, changed=changed, confidence="sticky"
        )

    confidence: Confidence = "high" if best_score >= 2 else "medium"
    return LocaleDecision(
        locale=best_code,
        source="detected",
        changed=(primary_language_subtag(current_locale) != best_code),
        confidence=confidence,
    )
