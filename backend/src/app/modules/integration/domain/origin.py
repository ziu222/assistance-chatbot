"""Allowlist origin nơi được nhúng widget.

Giá trị do tenant cấu hình và được ghép vào header CSP, nên chỉ nhận đúng dạng
scheme://host[:port] (hoặc wildcard một cấp https://*.domain.tld[:port] khi bật opt-in);
mọi thứ khác bị bỏ để không chèn được directive/header.
"""

import re
from typing import Any
from urllib.parse import urlsplit

_EXACT_ORIGIN = re.compile(r"https?://[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?")
# Wildcard một cấp: bắt buộc https://, tối thiểu 2 nhãn sau "*." (vd https://*.shop.vn).
_WILDCARD_ORIGIN = re.compile(
    r"https://\*\.[a-z0-9]([a-z0-9-]*[a-z0-9])?"
    r"(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:\d{1,5})?"
)


def is_wildcard_origin(origin: str) -> bool:
    """Trả True nếu chuỗi đã chuẩn hóa là wildcard một cấp hợp lệ (`https://*.domain.tld`)."""
    return bool(_WILDCARD_ORIGIN.fullmatch(origin))


def valid_origins(allowed: Any, *, allow_wildcard: bool = False) -> list[str]:
    if not isinstance(allowed, list):
        return []
    result = []
    for item in allowed:
        if isinstance(item, str):
            origin = item.strip().lower().removesuffix("/")
            # fullmatch: "$" của re vẫn khớp trước "\n"
            if _EXACT_ORIGIN.fullmatch(origin) or (
                allow_wildcard and _WILDCARD_ORIGIN.fullmatch(origin)
            ):
                result.append(origin)
    return result


def extract_origin_from_referer(referer: str | None) -> str | None:
    """Trích xuất origin sạch (`scheme://host[:port]`) từ header Referer; không giữ path/query."""
    if not isinstance(referer, str):
        return None
    raw = referer.strip()
    if not raw or any(ch in raw for ch in ("\r", "\n", " ", "\t")):
        return None
    try:
        parts = urlsplit(raw)
        port = parts.port
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        return None
    candidate = f"{scheme}://{host}:{port}" if port is not None else f"{scheme}://{host}"
    return candidate if _EXACT_ORIGIN.fullmatch(candidate) else None


def origin_matches_allowlist(origin: str, allowed_origins: list[str]) -> bool:
    """Kiểm tra một origin cụ thể có khớp allowlist (bao gồm wildcard một cấp) hay không."""
    clean = origin.strip().lower().removesuffix("/")
    if not _EXACT_ORIGIN.fullmatch(clean):
        return False
    for pattern in allowed_origins:
        if clean == pattern:
            return True
        if _WILDCARD_ORIGIN.fullmatch(pattern) and clean.startswith("https://"):
            suffix = pattern.removeprefix("https://*")  # ".shop.vn" hoặc ".shop.vn:8443"
            host_port = clean.removeprefix("https://")
            if host_port.endswith(suffix):
                subdomain = host_port[: -len(suffix)]
                if subdomain and "." not in subdomain:
                    return True
    return False


def frame_ancestors(origins: list[str]) -> str:
    return " ".join(origins) if origins else "'none'"
