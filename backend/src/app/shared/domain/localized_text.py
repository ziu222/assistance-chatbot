"""Kiểu `LocalizedText` và hàm phân giải fallback đa ngôn ngữ (thiết kế 07 §4.2, ADR-0040).

Tương thích ngược 100%: cấu hình JSONB chấp nhận cả chuỗi đơn cũ (`"Xin chào {shop_name}"`) lẫn
bản đồ đa ngôn ngữ (`{"vi": "Xin chào {shop_name}", "en": "Hello from {shop_name}"}`).
Không bao giờ ném lỗi thiếu bản dịch lúc chạy thật: fallback `locale -> default_locale -> "default"
-> giá trị hợp lệ đầu tiên`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from app.shared.domain.locale_pack import DEFAULT_LOCALE

LocalizedText = str | dict[str, str]

_LOCALE_KEY_RE = re.compile(r"^(?:default|[a-z]{2,3}(?:-[a-z0-9]{2,8})*)$")


def _normalize_locale_key(raw: str) -> str:
    return raw.strip().replace("_", "-").lower()


def _candidate_keys(locale: str | None) -> tuple[str, ...]:
    if not locale:
        return ()
    norm = _normalize_locale_key(locale)
    if not norm:
        return ()
    primary = norm.split("-", 1)[0]
    if primary != norm:
        return (norm, primary)
    return (norm,)


def iter_localized_values(value: LocalizedText | None) -> tuple[str, ...]:
    """Trả toàn bộ chuỗi con trong `LocalizedText` (dùng để kiểm biến `{...}` và độ dài)."""
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(value.values())


def validate_localized_text(
    value: LocalizedText | None,
    *,
    max_length: int,
    min_length: int = 0,
    allow_none: bool = False,
    require_non_empty: bool = False,
    field_name: str = "text",
) -> LocalizedText | None:
    """Kiểm hợp lệ cho cả `str` lẫn `dict[str, str]` mà không làm hỏng định dạng gốc."""
    if value is None:
        if allow_none:
            return None
        raise ValueError(f"{field_name} cannot be null")

    if isinstance(value, str):
        if len(value) > max_length:
            raise ValueError(f"{field_name} exceeds max length {max_length}")
        if len(value) < min_length:
            raise ValueError(f"{field_name} must be at least {min_length} characters")
        if require_non_empty and not value.strip():
            raise ValueError(f"{field_name} cannot be empty")
        return value

    if not isinstance(value, Mapping):
        raise ValueError(f"{field_name} must be a string or locale mapping")

    cleaned: dict[str, str] = {}
    for raw_key, raw_val in value.items():
        if not isinstance(raw_key, str) or not isinstance(raw_val, str):
            raise ValueError(f"{field_name} locale keys and values must be strings")
        key = _normalize_locale_key(raw_key)
        if not _LOCALE_KEY_RE.fullmatch(key):
            raise ValueError(f"{field_name} has invalid locale key {raw_key!r}")
        if key in cleaned:
            raise ValueError(f"{field_name} has duplicate locale key {key!r}")
        if len(raw_val) > max_length:
            raise ValueError(f"{field_name}[{key}] exceeds max length {max_length}")
        if len(raw_val) < min_length:
            raise ValueError(f"{field_name}[{key}] must be at least {min_length} characters")
        if require_non_empty and not raw_val.strip():
            raise ValueError(f"{field_name}[{key}] cannot be empty")
        cleaned[key] = raw_val

    if not cleaned and (require_non_empty or min_length > 0):
        raise ValueError(f"{field_name} locale mapping cannot be empty")
    return cleaned


def resolve_localized_text(
    value: LocalizedText | None,
    *,
    locale: str | None = None,
    default_locale: str = DEFAULT_LOCALE,
) -> str | None:
    """Phân giải theo thứ tự `locale -> default_locale -> "default" -> bản hợp lệ đầu tiên`."""
    if value is None:
        return None
    if isinstance(value, str):
        return value

    normalized_map = {_normalize_locale_key(k): v for k, v in value.items() if isinstance(v, str)}
    search_order = (
        *_candidate_keys(locale),
        *_candidate_keys(default_locale),
        "default",
    )
    for key in search_order:
        text = normalized_map.get(key)
        if text and text.strip():
            return text

    for text in normalized_map.values():
        if text and text.strip():
            return text
    return None
