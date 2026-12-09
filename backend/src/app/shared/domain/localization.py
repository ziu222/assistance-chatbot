"""Hàm thuần kiểm cấu hình bản địa hóa cấp tenant / nhân viên / hội thoại (thiết kế 07 §8.1)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.shared.domain.currency import CURRENCY_SPECS, DEFAULT_CURRENCY
from app.shared.domain.locale_pack import (
    DEFAULT_LOCALE,
    load_locale_packs,
    primary_language_subtag,
)


@dataclass(frozen=True)
class TenantLocalization:
    default_locale: str = DEFAULT_LOCALE
    supported_locales: tuple[str, ...] = (DEFAULT_LOCALE,)
    autopilot_locales: tuple[str, ...] = (DEFAULT_LOCALE,)
    currency: str = DEFAULT_CURRENCY


def _dedupe_locales(raw: Sequence[str], *, field_name: str, known: set[str]) -> tuple[str, ...]:
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        code = primary_language_subtag(item)
        if not code or code not in known:
            raise ValueError(f"{field_name} contains unsupported locale {item!r}")
        if code not in seen:
            seen.add(code)
            out.append(code)
    return tuple(out)


def validate_ui_locale(raw: str) -> str:
    packs = load_locale_packs()
    code = primary_language_subtag(raw)
    if not code or code not in packs:
        raise ValueError(f"Unsupported ui_locale {raw!r}")
    return code


def validate_conversation_locale(raw: str | None) -> str | None:
    if raw is None:
        return None
    packs = load_locale_packs()
    code = primary_language_subtag(raw)
    if not code or code not in packs:
        raise ValueError(f"Unsupported conversation locale {raw!r}")
    return code


def validate_tenant_localization(
    *,
    default_locale: str,
    supported_locales: Sequence[str],
    autopilot_locales: Sequence[str],
    currency: str,
) -> TenantLocalization:
    packs = load_locale_packs()
    known_locales = set(packs)

    default_code = primary_language_subtag(default_locale)
    if not default_code or default_code not in known_locales:
        raise ValueError(f"Unsupported default_locale {default_locale!r}")

    supported = _dedupe_locales(
        supported_locales, field_name="supported_locales", known=known_locales
    )
    if not supported:
        raise ValueError("supported_locales cannot be empty")
    if default_code not in supported:
        raise ValueError(f"default_locale {default_code!r} must be included in supported_locales")

    autopilot = _dedupe_locales(
        autopilot_locales, field_name="autopilot_locales", known=known_locales
    )
    supported_set = set(supported)
    for code in autopilot:
        if code not in supported_set:
            raise ValueError(f"autopilot_locales entry {code!r} must be in supported_locales")
        if not packs[code].safety.order_claim_patterns:
            raise ValueError(f"LocalePack {code!r} is missing safety order_claim_patterns")

    currency_code = currency.strip().upper()
    if currency_code not in CURRENCY_SPECS:
        raise ValueError(f"Unsupported currency {currency!r}")

    return TenantLocalization(
        default_locale=default_code,
        supported_locales=supported,
        autopilot_locales=autopilot,
        currency=currency_code,
    )


def missing_autopilot_locale_evals(
    previous_autopilot: Sequence[str],
    next_autopilot: Sequence[str],
    *,
    default_locale: str,
    eval_counts_by_locale: Mapping[str, int],
    min_cases: int = 1,
) -> tuple[str, ...]:
    """Trả các locale MỚI bật Autopilot (khác `default_locale`) chưa đủ ca eval hoạt động."""
    prev_set = set(previous_autopilot)
    missing: list[str] = []
    for loc in next_autopilot:
        if loc in prev_set or loc == default_locale:
            continue
        if int(eval_counts_by_locale.get(loc, 0)) < min_cases:
            missing.append(loc)
    return tuple(missing)


def available_locales_payload() -> dict:
    """Payload cho `GET /api/v1/locales` — UI dựng dropdown động từ registry."""
    packs = load_locale_packs()
    locales = [
        {
            "code": pack.code,
            "name": pack.name,
            "native_name": pack.native_name,
            "script": pack.script,
            "autopilot_capable": bool(pack.safety.order_claim_patterns),
        }
        for _, pack in sorted(packs.items())
    ]
    currencies = [
        {
            "code": spec.code,
            "decimals": spec.decimals,
            "symbol": spec.symbol,
        }
        for _, spec in sorted(CURRENCY_SPECS.items())
    ]
    return {"locales": locales, "currencies": currencies}
