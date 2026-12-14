"""Quy tắc adapter kênh (Messenger 24h, Zalo OA), `ChannelCapabilities` và độ mới catalog
(thiết kế 03 §6, ADR-0036, thiết kế 06 §5.2, §5.4, A6).

Hàm thuần, không I/O:
- `ChannelCapabilities`: khai báo cửa sổ trả lời, hỗ trợ link/nút bấm, độ dài tối đa của từng kênh.
- Messenger: chỉ cho phép tự gửi trong cửa sổ 24 giờ kể từ tin khách cuối.
- Zalo OA: theo quy định tin phản hồi của Zalo OA (trong 48 giờ kể từ tin khách cuối, tối đa 8 tin
  phản hồi liên tiếp, và chưa hết hạn mức cấu hình trên kết nối).
- Kênh khác (Shopee, TikTok Shop, ...): mặc định chặn (`unsupported_provider`).
- `is_catalog_stale`: khi nháp có số tiền trích từ sản phẩm catalog đồng bộ cũ hơn ngưỡng (hoặc
  sản phẩm đã bị ẩn/xóa), chặn bằng `catalog_stale` để lùi về Learning.
"""

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from app.shared.domain.text import extract_amounts

MESSENGER_WINDOW = timedelta(hours=24)
ZALO_OA_WINDOW = timedelta(hours=48)
ZALO_OA_MAX_REPLIES = 8
SHOPEE_DEDUP_WINDOW = timedelta(hours=24)
DEFAULT_CATALOG_MAX_AGE_HOURS = 24

SHOPEE_ALLOWED_DOMAINS: tuple[str, ...] = (
    "shopee.vn",
    "shope.ee",
    "s.shopee.vn",
    "shopee.com",
    "shopee.sg",
)
TIKTOK_ALLOWED_DOMAINS: tuple[str, ...] = (
    "tiktok.com",
    "shop.tiktok.com",
    "vt.tiktok.com",
    "vm.tiktok.com",
)
_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
_OFF_PLATFORM_HANDLE_RE = re.compile(
    r"(?<![A-Za-z0-9.-])(?:zalo\.me|t\.me|fb\.me|m\.me)/\S+",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ChannelCapabilities:
    reply_window: timedelta | None
    supports_links: bool
    supports_buttons: bool
    max_text_length: int
    allowed_link_domains: tuple[str, ...] | None = None
    dedup_window: timedelta | None = None
    delivery_ready: bool = True


CHANNEL_CAPABILITIES: dict[str, ChannelCapabilities] = {
    "webchat": ChannelCapabilities(
        reply_window=None,
        supports_links=True,
        supports_buttons=False,
        max_text_length=4_000,
    ),
    "messenger": ChannelCapabilities(
        reply_window=MESSENGER_WINDOW,
        supports_links=True,
        supports_buttons=True,
        max_text_length=2_000,
    ),
    "zalo_oa": ChannelCapabilities(
        reply_window=ZALO_OA_WINDOW,
        supports_links=True,
        supports_buttons=True,
        max_text_length=2_000,
    ),
    "shopee": ChannelCapabilities(
        reply_window=None,
        supports_links=True,
        supports_buttons=False,
        max_text_length=2_000,
        allowed_link_domains=SHOPEE_ALLOWED_DOMAINS,
        dedup_window=SHOPEE_DEDUP_WINDOW,
        delivery_ready=False,
    ),
    "tiktok": ChannelCapabilities(
        reply_window=None,
        supports_links=True,
        supports_buttons=False,
        max_text_length=2_000,
        allowed_link_domains=TIKTOK_ALLOWED_DOMAINS,
        dedup_window=None,
        delivery_ready=False,
    ),
    "pancake_shopee": ChannelCapabilities(
        reply_window=None,
        supports_links=True,
        supports_buttons=False,
        max_text_length=2_000,
        allowed_link_domains=SHOPEE_ALLOWED_DOMAINS,
        dedup_window=SHOPEE_DEDUP_WINDOW,
        delivery_ready=False,
    ),
    "pancake_tiktok": ChannelCapabilities(
        reply_window=None,
        supports_links=True,
        supports_buttons=False,
        max_text_length=2_000,
        allowed_link_domains=TIKTOK_ALLOWED_DOMAINS,
        dedup_window=None,
        delivery_ready=False,
    ),
}


def capabilities_for(provider: str) -> ChannelCapabilities | None:
    """Trả `ChannelCapabilities` của kênh, hoặc `None` nếu kênh chưa được hỗ trợ."""
    return CHANNEL_CAPABILITIES.get(provider)


def _domain_matches(host: str, allowed_domains: tuple[str, ...]) -> bool:
    normalized = host.strip().lower().rstrip(".")
    return any(normalized == d or normalized.endswith(f".{d}") for d in allowed_domains)


def has_disallowed_external_link(text: str, allowed_domains: tuple[str, ...] | None) -> bool:
    """Phát hiện URL ngoài allowlist của sàn hoặc link điều hướng off-platform (Zalo/FB/TG)."""
    if not text or allowed_domains is None:
        return False
    if _OFF_PLATFORM_HANDLE_RE.search(text):
        return True
    for raw_url in _URL_RE.findall(text):
        cleaned = raw_url.rstrip(".,;:!?)]}")
        host = urlparse(cleaned).hostname
        if not host or not _domain_matches(host, allowed_domains):
            return True
    return False


def normalize_reply_hash(text: str) -> str:
    """Hash chuẩn hóa nội dung trả lời để phát hiện lặp nguyên văn trong cửa sổ chống spam."""
    normalized = " ".join(text.split()).lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def is_duplicate_reply_in_window(
    text: str,
    recent_replies: Sequence[tuple[str, datetime]],
    *,
    now: datetime,
    window: timedelta,
) -> bool:
    """Trả True nếu đã gửi nguyên văn nội dung giống hệt tới cùng buyer trong `window`."""
    normalized = " ".join(text.split()).lower()
    if not normalized or not recent_replies:
        return False
    target_hash = normalize_reply_hash(text)
    for prev_text, sent_at in recent_replies:
        age = now - sent_at
        if timedelta(0) <= age <= window and normalize_reply_hash(prev_text) == target_hash:
            return True
    return False


@dataclass(frozen=True)
class ChannelDecision:
    allowed: bool
    reason: str | None = None


def check_channel_send(
    provider: str,
    *,
    last_customer_at: datetime | None,
    now: datetime,
    replies_since_customer: int = 0,
    config: Mapping[str, Any] | None = None,
    text_length: int | None = None,
    text: str | None = None,
    recent_replies: Sequence[tuple[str, datetime]] = (),
    check_delivery_ready: bool = True,
) -> ChannelDecision:
    """Kiểm tra điều kiện gửi tin theo từng adapter kênh (cửa sổ, hạn mức, độ dài, link, dedup)."""
    capabilities = capabilities_for(provider)
    if capabilities is None:
        return ChannelDecision(False, "unsupported_provider")

    if text is not None and capabilities.allowed_link_domains is not None:
        if has_disallowed_external_link(text, capabilities.allowed_link_domains):
            return ChannelDecision(False, "disallowed_external_link")

    if text is not None and capabilities.dedup_window is not None:
        if is_duplicate_reply_in_window(
            text, recent_replies, now=now, window=capabilities.dedup_window
        ):
            return ChannelDecision(False, "duplicate_reply_24h")

    adapter_ready = capabilities.delivery_ready or bool((config or {}).get("chat_adapter_enabled"))
    if check_delivery_ready and not adapter_ready:
        return ChannelDecision(False, "unsupported_provider")

    if provider == "messenger":
        if last_customer_at is None or (now - last_customer_at) > MESSENGER_WINDOW:
            return ChannelDecision(False, "messenger_window_expired")
    elif provider == "zalo_oa":
        cfg = config or {}
        if cfg.get("quota_exhausted"):
            return ChannelDecision(False, "zalo_quota_exhausted")
        if last_customer_at is None or (now - last_customer_at) > ZALO_OA_WINDOW:
            return ChannelDecision(False, "zalo_window_expired")
        if replies_since_customer >= ZALO_OA_MAX_REPLIES:
            return ChannelDecision(False, "zalo_reply_limit")

    effective_len = (
        text_length if text_length is not None else (len(text) if text is not None else None)
    )
    if effective_len is not None and effective_len > capabilities.max_text_length:
        return ChannelDecision(False, "message_too_long")
    return ChannelDecision(True)


def is_catalog_stale(
    *,
    reply_text: str,
    cited_product_synced_at: Sequence[datetime | None],
    missing_products: bool = False,
    now: datetime,
    max_age_hours: int = DEFAULT_CATALOG_MAX_AGE_HOURS,
) -> bool:
    """Trả True nếu nháp chứa số tiền từ sản phẩm catalog đồng bộ cũ hơn `max_age_hours`."""
    if not extract_amounts(reply_text):
        return False
    if missing_products:
        return True
    if not cited_product_synced_at:
        return False
    cutoff = timedelta(hours=max_age_hours)
    return any(ts is None or (now - ts) > cutoff for ts in cited_product_synced_at)
