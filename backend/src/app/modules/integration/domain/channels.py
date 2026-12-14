"""Quy tắc kiểm tra dữ liệu và hàm thuần cho kết nối kênh bán hàng (O5)."""

import hashlib
import re
import unicodedata

from app.modules.integration.domain.origin import is_wildcard_origin, valid_origins

MAX_PAGE_ID_LENGTH = 128
MIN_SECRET_LENGTH = 8
MAX_SECRET_LENGTH = 1024
MAX_ALLOWED_ORIGINS = 10
MAX_GREETING_LENGTH = 300
MAX_PRIVACY_URL_LENGTH = 500

_PAGE_ID_RE = re.compile(r"[A-Za-z0-9._-]+")


class InvalidChannelInput(ValueError):
    """Đầu vào kết nối kênh không hợp lệ."""


def normalize_account_id(raw: str, field_name: str = "page_id") -> str:
    """Chuẩn hóa và kiểm tra ID tài khoản kênh (`page_id`, `oa_id`, `app_id`)."""
    if not isinstance(raw, str):
        raise InvalidChannelInput(f"{field_name} must be a string")
    value = raw.strip()
    if not value:
        raise InvalidChannelInput(f"{field_name} must not be empty")
    if len(value) > MAX_PAGE_ID_LENGTH:
        raise InvalidChannelInput(f"{field_name} must be at most {MAX_PAGE_ID_LENGTH} characters")
    if not _PAGE_ID_RE.fullmatch(value):
        raise InvalidChannelInput(f"{field_name} contains invalid characters")
    return value


def normalize_page_id(raw: str) -> str:
    """Chuẩn hóa và kiểm tra `page_id` (bắt buộc không rỗng, <= 128 ký tự, không khoảng trắng)."""
    return normalize_account_id(raw, "page_id")


def normalize_secret(raw: str, field_name: str) -> str:
    """Chuẩn hóa và kiểm tra token/secret (8..1024 ký tự, không ký tự điều khiển)."""
    if not isinstance(raw, str):
        raise InvalidChannelInput(f"{field_name} must be a string")
    value = raw.strip()
    if not value:
        raise InvalidChannelInput(f"{field_name} must not be empty")
    if any(unicodedata.category(ch) == "Cc" for ch in value):
        raise InvalidChannelInput(f"{field_name} contains invalid control characters")
    if not (MIN_SECRET_LENGTH <= len(value) <= MAX_SECRET_LENGTH):
        raise InvalidChannelInput(
            f"{field_name} must be between {MIN_SECRET_LENGTH} and {MAX_SECRET_LENGTH} characters"
        )
    return value


def verify_token_hash(verify_token: str) -> str:
    """Băm SHA-256 `verify_token` để tra nhanh ở `config->>'verify_token_hash'`."""
    return hashlib.sha256(verify_token.encode("utf-8")).hexdigest()


_WEBHOOK_PATHS: dict[str, str] = {
    "messenger": "/webhooks/messenger",
    "zalo_oa": "/webhooks/zalo",
    "shopee": "/webhooks/shopee",
    "tiktok": "/webhooks/tiktok",
    "pancake_shopee": "/webhooks/pancake",
    "pancake_tiktok": "/webhooks/pancake",
}


def build_webhook_url(public_origin: str, provider: str) -> str | None:
    """Trả URL webhook công khai theo provider (`None` nếu kênh không dùng webhook)."""
    path = _WEBHOOK_PATHS.get(provider)
    if path is None:
        return None
    origin = public_origin.strip().rstrip("/")
    return f"{origin}{path}" if origin else path


def build_standalone_chat_url(public_origin: str, public_key: str | None) -> str | None:
    """Trả URL trang chat độc lập `/c/{public_key}` cho kênh webchat (dùng cho link bio, QR)."""
    key = (public_key or "").strip()
    if not key:
        return None
    origin = public_origin.strip().rstrip("/")
    return f"{origin}/c/{key}" if origin else f"/c/{key}"


def normalize_allowed_origins(raw: list[str], *, allow_wildcard: bool = False) -> list[str]:
    """Kiểm tra và chuẩn hóa danh sách origin được phép nhúng widget (1..10 origin hợp lệ)."""
    if not isinstance(raw, list) or not raw:
        raise InvalidChannelInput("allowed_origins must contain at least one origin")
    if len(raw) > MAX_ALLOWED_ORIGINS:
        raise InvalidChannelInput(f"allowed_origins allows at most {MAX_ALLOWED_ORIGINS} origins")
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw:
        parsed = valid_origins([item], allow_wildcard=True)
        if not parsed:
            raise InvalidChannelInput(f"invalid origin: {item!r}")
        origin = parsed[0]
        if is_wildcard_origin(origin) and not allow_wildcard:
            raise InvalidChannelInput(
                "wildcard origin requires explicit opt-in (allow_wildcard=true)"
            )
        if origin not in seen:
            seen.add(origin)
            cleaned.append(origin)
    return cleaned


def normalize_webchat_public_config(
    *, greeting: str | None = None, privacy_url: str | None = None
) -> dict[str, str]:
    """Chuẩn hóa cấu hình công khai của widget webchat (`greeting`, `privacy_url`)."""
    out: dict[str, str] = {}
    if greeting is not None:
        g = greeting.strip()
        if len(g) > MAX_GREETING_LENGTH:
            raise InvalidChannelInput(f"greeting must be at most {MAX_GREETING_LENGTH} characters")
        if g:
            out["greeting"] = g
    if privacy_url is not None:
        u = privacy_url.strip()
        if len(u) > MAX_PRIVACY_URL_LENGTH:
            raise InvalidChannelInput(
                f"privacy_url must be at most {MAX_PRIVACY_URL_LENGTH} characters"
            )
        if u:
            if not u.startswith("https://"):
                raise InvalidChannelInput("privacy_url must start with https://")
            out["privacy_url"] = u
    return out
