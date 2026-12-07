"""Registry gói ngôn ngữ khai báo (`LocalePack`, ADR-0040) — hàm thuần, biên dịch một lần.

Thêm ngôn ngữ mới = thêm một file `locales/<code>.toml`. Không rẽ nhánh `if locale == ...` ở lõi.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from types import MappingProxyType
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared.domain.text import fold

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LOCALE = "vi"
ScriptKind = Literal["latin", "japanese", "hangul", "thai", "han"]
_BCP47_RE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$")

ORDER_FIELD_KEYS: tuple[str, ...] = (
    "product",
    "variant",
    "quantity",
    "name",
    "phone",
    "address",
    "delivery_time",
    "note",
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class LocaleRules(_Strict):
    greeting_words: tuple[str, ...] = Field(min_length=1)
    thanks_words: tuple[str, ...] = Field(min_length=1)
    handoff_phrases: tuple[str, ...] = Field(min_length=1)
    greeting_reply: str = Field(min_length=1, max_length=500)
    thanks_reply: str = Field(min_length=1, max_length=500)


class LocaleSafety(_Strict):
    order_claim_patterns: tuple[str, ...] = Field(min_length=1)
    positive_order_claim_examples: tuple[str, ...] = Field(min_length=1)
    negative_order_claim_examples: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_regexes(self) -> LocaleSafety:
        for raw in self.order_claim_patterns:
            if not raw.strip():
                raise ValueError("empty order_claim_pattern")
            compiled = re.compile(raw, re.IGNORECASE)
            if compiled.search(""):
                raise ValueError(f"order_claim_pattern matches empty string: {raw!r}")
        return self


class LocaleDetection(_Strict):
    markers: tuple[str, ...] = Field(min_length=1)


class LocalePack(_Strict):
    code: str = Field(pattern=r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$")
    name: str = Field(min_length=1, max_length=80)
    native_name: str = Field(min_length=1, max_length=80)
    script: ScriptKind
    rules: LocaleRules
    safety: LocaleSafety
    detection: LocaleDetection
    order_fields: dict[str, str]

    @model_validator(mode="after")
    def _check_fields(self) -> LocalePack:
        missing = [k for k in ORDER_FIELD_KEYS if not (self.order_fields.get(k) or "").strip()]
        extra = sorted(set(self.order_fields) - set(ORDER_FIELD_KEYS))
        if missing or extra:
            raise ValueError(
                f"locale {self.code} order_fields mismatch: missing={missing}, extra={extra}"
            )
        return self

    def field_label(self, key: str) -> str:
        return self.order_fields.get(key, key)


@dataclass(frozen=True)
class LocaleResolution:
    pack: LocalePack
    requested: str
    resolved: str
    is_exact: bool


def normalize_locale_tag(tag: str | None) -> str:
    """Chuẩn hóa thẻ BCP-47 về chữ thường, đổi `_` sang `-` (vd `'en_US'` -> `'en-us'`)."""
    if not tag:
        return ""
    cleaned = tag.strip().lower().replace("_", "-")
    return cleaned if _BCP47_RE.match(cleaned) else ""


def primary_language_subtag(tag: str | None) -> str:
    norm = normalize_locale_tag(tag)
    return norm.split("-", 1)[0] if norm else ""


@cache
def load_locale_packs() -> Mapping[str, LocalePack]:
    """Nạp và kiểm tra mọi `locales/*.toml` một lần duy nhất."""
    packs: dict[str, LocalePack] = {}
    for path in sorted(LOCALES_DIR.glob("*.toml")):
        with path.open("rb") as f:
            pack = LocalePack.model_validate(tomllib.load(f))
        if pack.code != path.stem:
            raise ValueError(f"locale code {pack.code!r} does not match filename {path.name!r}")
        if pack.code in packs:
            raise ValueError(f"duplicate locale code {pack.code!r}")
        packs[pack.code] = pack
    if DEFAULT_LOCALE not in packs:
        raise RuntimeError(f"default locale pack {DEFAULT_LOCALE!r} is missing")
    return MappingProxyType(packs)


@cache
def _compiled_order_claims(code: str) -> tuple[re.Pattern[str], ...]:
    pack = load_locale_packs()[code]
    return tuple(re.compile(p, re.IGNORECASE) for p in pack.safety.order_claim_patterns)


def normalize_for_pack(text: str, pack: LocalePack) -> str:
    """Chuẩn hóa chuỗi để khớp rule/regex theo hệ chữ của `pack`."""
    if pack.script == "latin":
        return fold(text)
    return " ".join(text.lower().split())


def matches_order_claim(reply: str, pack: LocalePack) -> bool:
    """Kiểm nháp có tự nhận 'đã chốt/xác nhận đơn' ở ngôn ngữ của `pack` hay không (ADR-0035)."""
    target = normalize_for_pack(reply, pack)
    return any(rx.search(target) for rx in _compiled_order_claims(pack.code))


def resolve_locale_pack(code: str | None, *, fallback: str = DEFAULT_LOCALE) -> LocaleResolution:
    """Tra `LocalePack` có hạ cấp an toàn: `'en-US'` -> `'en'` (`is_exact=True`);
    ngôn ngữ chưa cài (`'fr'`) -> `fallback` (`is_exact=False` để `SendGate` khóa Autopilot).
    """
    packs = load_locale_packs()
    fb = fallback if fallback in packs else DEFAULT_LOCALE
    norm = normalize_locale_tag(code)
    if norm in packs:
        return LocaleResolution(packs[norm], requested=norm, resolved=norm, is_exact=True)
    primary = primary_language_subtag(norm)
    if primary in packs:
        return LocaleResolution(packs[primary], requested=norm, resolved=primary, is_exact=True)
    return LocaleResolution(packs[fb], requested=norm or fb, resolved=fb, is_exact=False)


def bounded_metric_locale(code: str | None) -> str:
    """Giới hạn nhãn `locale` cho Prometheus: chỉ trả mã trong registry hoặc `'other'`."""
    res = resolve_locale_pack(code)
    return res.resolved if res.is_exact else "other"
