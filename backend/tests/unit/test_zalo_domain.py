"""Kiểm thử hàm thuần xử lý webhook Zalo OA: xác minh MAC SHA-256 và chuẩn hóa sự kiện."""

import hashlib
import json
from datetime import UTC, datetime

from app.modules.integration.domain.zalo import (
    extract_zalo_routing,
    parse_zalo_webhook,
    verify_zalo_signature,
)


def _mac(app_id: str, raw_body: bytes, timestamp: str, secret: str) -> str:
    digest = hashlib.sha256(
        f"{app_id}{raw_body.decode('utf-8')}{timestamp}{secret}".encode()
    ).hexdigest()
    return f"mac={digest}"


def test_verify_zalo_signature_valid_and_invalid_cases():
    app_id = "1234567890"
    timestamp = "1732680000000"
    secret = "zalo-oa-secret-key-999"
    raw = json.dumps(
        {
            "app_id": app_id,
            "event_name": "user_send_text",
            "timestamp": timestamp,
            "message": {"text": "Chào shop ạ! Áo này còn size M không?"},
        },
        ensure_ascii=False,
    ).encode("utf-8")

    valid_sig = _mac(app_id, raw, timestamp, secret)
    assert verify_zalo_signature(app_id, raw, timestamp, secret, valid_sig) is True
    assert (
        verify_zalo_signature(app_id, raw, timestamp, secret, f"mac={valid_sig[4:].upper()}")
        is True
    )

    # Sai secret / body / timestamp / app_id / prefix
    assert verify_zalo_signature(app_id, raw, timestamp, "wrong-secret", valid_sig) is False
    assert verify_zalo_signature(app_id, raw + b" ", timestamp, secret, valid_sig) is False
    assert verify_zalo_signature(app_id, raw, "1732680000001", secret, valid_sig) is False
    assert verify_zalo_signature("999999", raw, timestamp, secret, valid_sig) is False
    assert verify_zalo_signature(app_id, raw, timestamp, secret, valid_sig[4:]) is False
    assert verify_zalo_signature(app_id, raw, timestamp, secret, "mac=") is False
    assert verify_zalo_signature(app_id, raw, timestamp, secret, None) is False
    assert verify_zalo_signature(app_id, b"\xff\xfe", timestamp, secret, valid_sig) is False


def test_extract_zalo_routing_supports_recipient_and_root_oa_id():
    payload = {
        "app_id": "app_1",
        "timestamp": "1732680000000",
        "recipient": {"id": "oa_123"},
        "event_name": "user_send_text",
    }
    assert extract_zalo_routing(payload) == ("oa_123", "app_1", "1732680000000")

    follow_payload = {
        "app_id": "app_1",
        "oa_id": "oa_456",
        "timestamp": 1732680000000,
        "event_name": "follow",
    }
    assert extract_zalo_routing(follow_payload) == ("oa_456", "app_1", "1732680000000")
    assert extract_zalo_routing({"app_id": "app_1"}) is None


def test_parse_zalo_webhook_text_and_ignores_non_text():
    payload = {
        "app_id": "app_1",
        "sender": {"id": "zalo_user_42"},
        "recipient": {"id": "oa_123"},
        "event_name": "user_send_text",
        "timestamp": "1732680000000",
        "message": {"msg_id": "zmsg_001", "text": "Cho em hỏi giá áo sơ mi"},
    }
    parsed = parse_zalo_webhook(payload)
    assert parsed is not None
    assert parsed.oa_id == "oa_123"
    assert parsed.app_id == "app_1"
    assert parsed.sender_id == "zalo_user_42"
    assert parsed.message_id == "zmsg_001"
    assert parsed.text == "Cho em hỏi giá áo sơ mi"
    assert parsed.occurred_at == datetime.fromtimestamp(1732680000.0, tz=UTC)

    # Bỏ qua sự kiện không phải user_send_text hoặc nội dung rỗng
    assert parse_zalo_webhook(payload | {"event_name": "oa_send_text"}) is None
    assert parse_zalo_webhook(payload | {"event_name": "user_send_image"}) is None
    assert parse_zalo_webhook(payload | {"event_name": "follow"}) is None
    assert parse_zalo_webhook(payload | {"message": {"msg_id": "zmsg_002", "text": "   "}}) is None
    assert parse_zalo_webhook(payload | {"message": {"msg_id": "", "text": "hi"}}) is None
