"""Cổng rule xác định đa ngôn ngữ (bước 2 của một run): không gọi LLM, không tốn tiền (§7.3).

Từ khóa và câu trả lời mẫu đọc từ `LocalePack` (`shared/domain/locales/*.toml`, ADR-0040).
"""

from dataclasses import dataclass
from typing import Literal

from app.shared.domain.locale_pack import DEFAULT_LOCALE, resolve_locale_pack
from app.shared.domain.locale_rules import evaluate_locale_rules

_DEFAULT_PACK = resolve_locale_pack(DEFAULT_LOCALE).pack
HANDOFF_PHRASES: tuple[str, ...] = _DEFAULT_PACK.rules.handoff_phrases
GREETING_REPLY: str = _DEFAULT_PACK.rules.greeting_reply
THANKS_REPLY: str = _DEFAULT_PACK.rules.thanks_reply


@dataclass(frozen=True)
class RuleOutcome:
    kind: Literal["handoff", "canned"]
    reply: str = ""
    matched: str = ""
    locale: str = DEFAULT_LOCALE


def apply_rules(customer_texts: list[str], *, locale: str | None = None) -> RuleOutcome | None:
    """`customer_texts`: các tin khách trong cụm `from..to`. None ⇒ đi tiếp xuống phân loại."""
    matched = evaluate_locale_rules(customer_texts, locale=locale)
    if matched is None:
        return None
    return RuleOutcome(
        kind=matched.kind,
        reply=matched.reply,
        matched=matched.matched,
        locale=matched.locale,
    )
