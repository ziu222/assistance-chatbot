"""Hàm thuần xử lý webhook Zalo OA: xác minh MAC SHA-256 và chuẩn hóa sự kiện.

Không I/O, không import framework/DB. Không bao giờ log secret hay nội dung tin nhắn.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class ZaloInbound:
    oa_id: str
    app_id: str
    sender_id: str
    message_id: str
    text: str
    occurred_at: datetime


def verify_zalo_signature(
    app_id: str,
    raw_body: bytes,
    timestamp: str,
    oa_secret_key: str,
    signature_header: str | None,
) -> bool:
    """Xác minh header `X-ZEvent-Signature` (`mac=<sha256_hex>`) bằng so sánh hằng thời gian.

    Công thức chính thức của Zalo OA Webhook:
        mac = sha256(app_id + raw_body_utf8 + timestamp + oa_secret_key)
    """
    if not signature_header or not app_id or not timestamp or not oa_secret_key:
        return False
    if not signature_header.startswith("mac="):
        return False
    provided = signature_header.removeprefix("mac=").strip().lower()
    if not provided:
        return False
    try:
        raw_text = raw_body.decode("utf-8")
    except UnicodeDecodeError:
        return False
    material = f"{app_id}{raw_text}{timestamp}{oa_secret_key}".encode()
    expected = hashlib.sha256(material).hexdigest()
    return hmac.compare_digest(provided, expected)


def _str_field(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ""
    return str(value).strip()


def extract_zalo_routing(payload: dict[str, Any]) -> tuple[str, str, str] | None:
    """Trích `(oa_id, app_id, timestamp)` từ payload webhook Zalo để tra kết nối & kiểm chữ ký."""
    if not isinstance(payload, dict):
        return None
    app_id = _str_field(payload.get("app_id"))
    timestamp = _str_field(payload.get("timestamp"))
    oa_id = _str_field(payload.get("oa_id"))
    if not oa_id:
        recipient = payload.get("recipient")
        if isinstance(recipient, dict):
            oa_id = _str_field(recipient.get("id"))
    if not oa_id or not app_id or not timestamp:
        return None
    return oa_id, app_id, timestamp


def _occurred_at(raw_timestamp: Any) -> datetime:
    if isinstance(raw_timestamp, (int, float)) and not isinstance(raw_timestamp, bool):
        ts_ms = float(raw_timestamp)
    elif isinstance(raw_timestamp, str) and raw_timestamp.strip().isdigit():
        ts_ms = float(raw_timestamp.strip())
    else:
        return datetime.now(UTC)
    if ts_ms > 1e12:
        return datetime.fromtimestamp(ts_ms / 1000.0, tz=UTC)
    return datetime.fromtimestamp(ts_ms, tz=UTC)


def parse_zalo_webhook(payload: dict[str, Any]) -> ZaloInbound | None:
    """Trích tin nhắn văn bản của khách từ payload webhook Zalo OA (`event_name == 'user_send_text'`).

    Bỏ qua các sự kiện khác (follow, unfollow, user_send_image, oa_send_text, ...).
    """
    if not isinstance(payload, dict) or payload.get("event_name") != "user_send_text":
        return None

    app_id = _str_field(payload.get("app_id"))
    recipient = payload.get("recipient")
    sender = payload.get("sender")
    message = payload.get("message")
    if not (isinstance(recipient, dict) and isinstance(sender, dict) and isinstance(message, dict)):
        return None

    oa_id = _str_field(recipient.get("id")) or _str_field(payload.get("oa_id"))
    sender_id = _str_field(sender.get("id"))
    message_id = _str_field(message.get("msg_id"))
    raw_text = message.get("text")
    if not oa_id or not app_id or not sender_id or not message_id:
        return None
    if not isinstance(raw_text, str) or not raw_text.strip():
        return None

    return ZaloInbound(
        oa_id=oa_id,
        app_id=app_id,
        sender_id=sender_id,
        message_id=message_id,
        text=raw_text,
        occurred_at=_occurred_at(payload.get("timestamp")),
    )
