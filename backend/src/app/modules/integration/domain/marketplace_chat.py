"""Pure inbound webhook signature verification & normalization for Phase B7 marketplace chat.

Supports both integration paths behind `NormalizedChannelEvent`:
- Path 1 (Direct Official API): `shopee` (v2.sellerchat push) & `tiktok` (Customer Service v2).
- Path 2 (Aggregator Bridge): `pancake_shopee` & `pancake_tiktok` (Pancake webhook).

Pure domain module: zero I/O, zero DB/HTTP imports, constant-time signature checks on raw bytes.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

MarketplaceChatProvider = Literal["shopee", "tiktok", "pancake_shopee", "pancake_tiktok"]
MARKETPLACE_CHAT_PROVIDERS: frozenset[str] = frozenset(
    {"shopee", "tiktok", "pancake_shopee", "pancake_tiktok"}
)


def _str_field(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    return str(value).strip()


def _safe_id(value: Any, *, max_len: int = 128) -> str:
    """Sanitize external identifier: forbid path separators, query/fragment, traversal & Cc."""
    raw = _str_field(value)
    if not raw or len(raw) > max_len:
        return ""
    if ".." in raw or any(ch in raw for ch in ("/", "\\", "?", "#", "\r", "\n", "\x00")):
        return ""
    return raw


def _parse_timestamp(raw: Any) -> datetime:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        ts = float(raw)
    elif isinstance(raw, str) and raw.strip().isdigit():
        ts = float(raw.strip())
    else:
        return datetime.now(UTC)
    if ts > 1e12:
        return datetime.fromtimestamp(ts / 1000.0, tz=UTC)
    return datetime.fromtimestamp(ts, tz=UTC)


@dataclass(frozen=True)
class MarketplaceChatInbound:
    provider: MarketplaceChatProvider
    external_account_id: str  # shop_id (Shopee/TikTok) or page_id (Pancake)
    sender_id: str  # buyer_id / conversation_id scoped to channel
    message_id: str  # msg_id / tts_notification_id for strict idempotency
    text: str
    occurred_at: datetime
    external_conversation_id: str | None = None


# ── Path 1A: Shopee Seller Chat Push Mechanism v2 ────────────────────────────


def verify_shopee_webhook_signature(
    webhook_url: str,
    raw_body: bytes,
    partner_key: str,
    authorization_header: str | None,
) -> bool:
    """Verify Shopee Push v2 `Authorization` header: HMAC-SHA256(partner_key, url + '|' + raw)."""
    if not webhook_url or not partner_key or not authorization_header:
        return False
    provided = authorization_header.strip().lower()
    if not provided:
        return False
    base = webhook_url.encode("utf-8") + b"|" + raw_body
    expected = hmac.new(partner_key.encode("utf-8"), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, expected)


def extract_shopee_shop_id(payload: dict[str, Any]) -> str | None:
    if not isinstance(payload, dict):
        return None
    shop_id = _str_field(payload.get("shop_id"))
    return shop_id or None


def parse_shopee_chat_webhook(payload: dict[str, Any]) -> MarketplaceChatInbound | None:
    """Parse Shopee sellerchat inbound buyer text push; ignores seller echoes & non-text events."""
    if not isinstance(payload, dict):
        return None
    shop_id = _safe_id(payload.get("shop_id"))
    data = payload.get("data")
    if not shop_id or not isinstance(data, dict):
        return None

    # Ignore echo messages sent by the seller/shop itself
    if data.get("from_seller") is True or _str_field(data.get("from_id")) == shop_id:
        return None

    content_obj = data.get("content")
    text_val = ""
    if isinstance(content_obj, dict):
        text_val = _str_field(content_obj.get("text"))
    elif isinstance(content_obj, str):
        text_val = content_obj.strip()
    if not text_val:
        text_val = _str_field(data.get("text"))
    if not text_val:
        return None

    message_id = _safe_id(data.get("message_id") or data.get("msg_id"))
    conv_id = _safe_id(data.get("conversation_id"))
    buyer_id = _safe_id(data.get("from_id") or data.get("buyer_id") or conv_id)
    if not message_id or not buyer_id:
        return None

    # Encode conversation_id + buyer_id so outbound delivery knows target conversation/buyer
    scoped_recipient = f"{conv_id}:{buyer_id}" if conv_id and conv_id != buyer_id else buyer_id
    return MarketplaceChatInbound(
        provider="shopee",
        external_account_id=shop_id,
        sender_id=scoped_recipient,
        message_id=message_id,
        text=text_val,
        occurred_at=_parse_timestamp(data.get("created_timestamp") or payload.get("timestamp")),
        external_conversation_id=conv_id or None,
    )


# ── Path 1B: TikTok Shop Customer Service Webhook v2 ─────────────────────────


def verify_tiktok_webhook_signature(
    app_key: str,
    raw_body: bytes,
    app_secret: str,
    authorization_header: str | None,
) -> bool:
    """Verify TikTok Shop Webhook v2 signature: HMAC-SHA256(app_secret, app_key + raw_body)."""
    if not app_key or not app_secret or not authorization_header:
        return False
    provided = authorization_header.strip().lower()
    if not provided:
        return False
    material = app_key.encode("utf-8") + raw_body
    expected = hmac.new(app_secret.encode("utf-8"), material, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, expected)


def extract_tiktok_shop_id(payload: dict[str, Any]) -> str | None:
    if not isinstance(payload, dict):
        return None
    shop_id = _str_field(payload.get("shop_id"))
    if shop_id:
        return shop_id
    data = payload.get("data")
    if isinstance(data, dict):
        return _str_field(data.get("shop_id")) or None
    return None


def parse_tiktok_chat_webhook(payload: dict[str, Any]) -> MarketplaceChatInbound | None:
    """Parse TikTok Shop Customer Service inbound buyer text event; ignores seller/system msgs."""
    if not isinstance(payload, dict):
        return None
    shop_id = extract_tiktok_shop_id(payload)
    data = payload.get("data")
    if not shop_id or not isinstance(data, dict):
        return None

    sender_role = _str_field(data.get("sender_role") or data.get("role")).upper()
    if sender_role and sender_role not in ("BUYER", "CUSTOMER"):
        return None
    if data.get("is_seller") is True:
        return None

    msg_type = _str_field(data.get("type") or data.get("message_type")).upper()
    if msg_type and msg_type not in ("TEXT", "1"):
        return None

    content_raw = data.get("content")
    text_val = ""
    if isinstance(content_raw, dict):
        text_val = _str_field(content_raw.get("content") or content_raw.get("text"))
    elif isinstance(content_raw, str):
        text_val = content_raw.strip()
    if not text_val:
        text_val = _str_field(data.get("text"))
    if not text_val:
        return None

    message_id = _safe_id(
        data.get("message_id")
        or payload.get("tts_notification_id")
        or data.get("tts_notification_id")
    )
    conv_id = _safe_id(data.get("conversation_id"))
    buyer_id = _safe_id(data.get("buyer_user_id") or data.get("sender_id") or conv_id)
    if not message_id or not buyer_id:
        return None

    scoped_recipient = f"{conv_id}:{buyer_id}" if conv_id and conv_id != buyer_id else buyer_id
    return MarketplaceChatInbound(
        provider="tiktok",
        external_account_id=shop_id,
        sender_id=scoped_recipient,
        message_id=message_id,
        text=text_val,
        occurred_at=_parse_timestamp(data.get("create_time") or payload.get("timestamp")),
        external_conversation_id=conv_id or None,
    )


# ── Path 2: Pancake Aggregator Bridge (Shopee & TikTok) ──────────────────────


def verify_pancake_webhook_signature(
    raw_body: bytes,
    webhook_secret: str,
    signature_header: str | None,
) -> bool:
    """Verify Pancake webhook HMAC-SHA256 signature on raw body bytes."""
    if not webhook_secret or not signature_header:
        return False
    provided = signature_header.strip()
    if provided.lower().startswith("sha256="):
        provided = provided[7:].strip()
    provided = provided.lower()
    if not provided:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided, expected)


def extract_pancake_routing(
    payload: dict[str, Any],
) -> tuple[MarketplaceChatProvider, str] | None:
    """Extract `(provider, page_id)` from Pancake webhook payload."""
    if not isinstance(payload, dict):
        return None
    platform = _str_field(payload.get("platform")).lower()
    if platform in ("shopee", "pancake_shopee"):
        provider: MarketplaceChatProvider = "pancake_shopee"
    elif platform in ("tiktok", "tiktok_shop", "pancake_tiktok"):
        provider = "pancake_tiktok"
    else:
        return None
    page_id = _safe_id(payload.get("page_id"))
    if not page_id:
        return None
    return provider, page_id


def parse_pancake_webhook(payload: dict[str, Any]) -> MarketplaceChatInbound | None:
    """Parse Pancake messaging/conversation webhook into `MarketplaceChatInbound`."""
    routing = extract_pancake_routing(payload)
    if routing is None:
        return None
    provider, page_id = routing

    msg = payload.get("message") if isinstance(payload.get("message"), dict) else payload
    if not isinstance(msg, dict):
        return None
    if msg.get("from_page") is True or msg.get("is_echo") is True:
        return None

    text_val = _str_field(msg.get("text") or msg.get("message") or msg.get("original_message"))
    if not text_val:
        return None

    message_id = _safe_id(msg.get("id") or msg.get("message_id") or payload.get("message_id"))
    conv_id = _safe_id(payload.get("conversation_id") or msg.get("conversation_id"))
    sender_obj = msg.get("sender") if isinstance(msg.get("sender"), dict) else {}
    sender_id = _safe_id(
        sender_obj.get("id") or msg.get("sender_id") or payload.get("sender_id") or conv_id
    )
    if not message_id or not sender_id:
        return None

    scoped_recipient = f"{conv_id}:{sender_id}" if conv_id and conv_id != sender_id else sender_id
    return MarketplaceChatInbound(
        provider=provider,
        external_account_id=page_id,
        sender_id=scoped_recipient,
        message_id=message_id,
        text=text_val,
        occurred_at=_parse_timestamp(msg.get("inserted_at") or payload.get("timestamp")),
        external_conversation_id=conv_id or None,
    )
