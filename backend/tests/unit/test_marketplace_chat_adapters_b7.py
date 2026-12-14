"""Unit & offline contract tests for Phase B7 Marketplace & Aggregator Chat Adapters."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.modules.integration.domain.channels import build_webhook_url
from app.modules.integration.domain.marketplace_chat import (
    extract_pancake_routing,
    extract_shopee_shop_id,
    extract_tiktok_shop_id,
    parse_pancake_webhook,
    parse_shopee_chat_webhook,
    parse_tiktok_chat_webhook,
    verify_pancake_webhook_signature,
    verify_shopee_webhook_signature,
    verify_tiktok_webhook_signature,
)
from app.modules.outbound.domain.channels import check_channel_send
from app.modules.outbound.infrastructure.marketplace_senders import (
    PROVIDER_AUTH_EXPIRED_ERROR,
    SHOPEE_DUPLICATE_ERROR,
    SHOPEE_SUBACCOUNT_ERROR,
    PancakeChatSender,
    ShopeeChatSender,
    TikTokChatSender,
)

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)


def test_webhook_urls_include_marketplace_and_aggregator_paths() -> None:
    assert (
        build_webhook_url("https://chat.shop.vn", "shopee")
        == "https://chat.shop.vn/webhooks/shopee"
    )
    assert (
        build_webhook_url("https://chat.shop.vn", "tiktok")
        == "https://chat.shop.vn/webhooks/tiktok"
    )
    assert (
        build_webhook_url("https://chat.shop.vn", "pancake_shopee")
        == "https://chat.shop.vn/webhooks/pancake"
    )
    assert (
        build_webhook_url("https://chat.shop.vn", "pancake_tiktok")
        == "https://chat.shop.vn/webhooks/pancake"
    )


def test_shopee_webhook_signature_and_parsing() -> None:
    payload = {
        "code": 10,
        "shop_id": 123456,
        "timestamp": 1734160000,
        "data": {
            "conversation_id": "conv_99",
            "message_id": "msg_sp_1",
            "from_id": 888001,
            "from_seller": False,
            "content": {"text": "Áo khoác size M còn không shop?"},
            "created_timestamp": 1734160000,
        },
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    url = "https://chat.shop.vn/webhooks/shopee"
    secret = "partner-secret-key"
    sig = hmac.new(secret.encode(), f"{url}|".encode() + raw, hashlib.sha256).hexdigest()

    assert verify_shopee_webhook_signature(url, raw, secret, sig) is True
    assert verify_shopee_webhook_signature(url, raw, secret, "bad-sig") is False
    assert extract_shopee_shop_id(payload) == "123456"

    parsed = parse_shopee_chat_webhook(payload)
    assert parsed is not None
    assert parsed.provider == "shopee"
    assert parsed.external_account_id == "123456"
    assert parsed.sender_id == "conv_99:888001"
    assert parsed.message_id == "msg_sp_1"
    assert "Áo khoác" in parsed.text

    # Seller echo must be ignored
    echo = {**payload, "data": {**payload["data"], "from_seller": True}}
    assert parse_shopee_chat_webhook(echo) is None


def test_tiktok_webhook_signature_and_parsing() -> None:
    payload = {
        "type": 14,
        "tts_notification_id": "tts_notif_777",
        "shop_id": "7495012345",
        "timestamp": 1734160010,
        "data": {
            "conversation_id": "tt_conv_1",
            "message_id": "tt_msg_1",
            "buyer_user_id": "buyer_42",
            "sender_role": "BUYER",
            "type": "TEXT",
            "content": {"content": "Ship HCM mấy ngày tới ạ?"},
            "create_time": 1734160010,
        },
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    app_key = "app_key_tt"
    app_secret = "app_secret_tt"
    sig = hmac.new(app_secret.encode(), app_key.encode() + raw, hashlib.sha256).hexdigest()

    assert verify_tiktok_webhook_signature(app_key, raw, app_secret, sig) is True
    assert verify_tiktok_webhook_signature(app_key, raw, "wrong", sig) is False
    assert extract_tiktok_shop_id(payload) == "7495012345"

    parsed = parse_tiktok_chat_webhook(payload)
    assert parsed is not None
    assert parsed.provider == "tiktok"
    assert parsed.external_account_id == "7495012345"
    assert parsed.sender_id == "tt_conv_1:buyer_42"
    assert parsed.message_id == "tt_msg_1"

    seller_msg = {**payload, "data": {**payload["data"], "sender_role": "SELLER"}}
    assert parse_tiktok_chat_webhook(seller_msg) is None


def test_pancake_webhook_signature_and_parsing() -> None:
    payload = {
        "platform": "shopee",
        "page_id": "pk_page_55",
        "conversation_id": "pk_conv_7",
        "timestamp": 1734160050,
        "message": {
            "id": "pk_msg_100",
            "sender": {"id": "cust_88"},
            "from_page": False,
            "text": "Cho mình xem bảng size",
        },
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    secret = "pancake-webhook-secret"
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()

    assert verify_pancake_webhook_signature(raw, secret, sig) is True
    assert verify_pancake_webhook_signature(raw, secret, "sha256=deadbeef") is False
    assert extract_pancake_routing(payload) == ("pancake_shopee", "pk_page_55")

    parsed = parse_pancake_webhook(payload)
    assert parsed is not None
    assert parsed.provider == "pancake_shopee"
    assert parsed.sender_id == "pk_conv_7:cust_88"
    assert parsed.message_id == "pk_msg_100"

    tiktok_payload = {**payload, "platform": "tiktok"}
    assert parse_pancake_webhook(tiktok_payload).provider == "pancake_tiktok"

    echo = {**payload, "message": {**payload["message"], "from_page": True}}
    assert parse_pancake_webhook(echo) is None


def test_check_channel_send_with_chat_adapter_enabled_still_enforces_compliance() -> None:
    cfg = {"env": "sandbox", "chat_adapter_enabled": True}
    ok = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        config=cfg,
        text="Sản phẩm còn size M tại https://shopee.vn/item-123 ạ",
    )
    assert ok.allowed is True

    # Link ngoài sàn vẫn bị chặn kể cả khi chat_adapter_enabled=True
    bad_link = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        config=cfg,
        text="Đặt qua zalo.me/0909123456 nhé",
    )
    assert not bad_link.allowed and bad_link.reason == "disallowed_external_link"

    # Lặp 24h Shopee vẫn bị chặn
    dup = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        config=cfg,
        text="Còn đủ size M L ạ",
        recent_replies=[("còn đủ size m l ạ", NOW - timedelta(hours=2))],
    )
    assert not dup.allowed and dup.reason == "duplicate_reply_24h"


@pytest.mark.asyncio
async def test_shopee_chat_sender_handles_success_and_marketplace_errors() -> None:
    responses = [
        httpx.Response(200, json={"error": "", "response": {"message_id": "sp_out_1"}}),
        httpx.Response(200, json={"error": "error_business", "message": "duplicate message"}),
        httpx.Response(200, json={"error": "shop_bound_subaccount", "message": "subaccount bound"}),
        httpx.Response(200, json={"error": "error_auth", "message": "invalid token"}),
        httpx.Response(429, text="rate limited"),
    ]
    idx = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal idx
        resp = responses[idx]
        idx += 1
        return resp

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ShopeeChatSender(client=client)
        common = dict(
            env="sandbox",
            shop_id="123456",
            partner_id="20001",
            partner_key="secret",
            access_token="tok",
            recipient_id="conv_9:888",
            text="Xin chào ạ",
        )
        r_ok = await sender.send_marketplace(**common)
        assert r_ok.ok and r_ok.provider_message_id == "sp_out_1"

        r_dup = await sender.send_marketplace(**common)
        assert not r_dup.ok and not r_dup.retryable and r_dup.error == SHOPEE_DUPLICATE_ERROR

        r_sub = await sender.send_marketplace(**common)
        assert not r_sub.ok and not r_sub.retryable and r_sub.error == SHOPEE_SUBACCOUNT_ERROR

        r_auth = await sender.send_marketplace(**common)
        assert (
            not r_auth.ok and not r_auth.retryable and r_auth.error == PROVIDER_AUTH_EXPIRED_ERROR
        )

        r_429 = await sender.send_marketplace(**common)
        assert not r_429.ok and r_429.retryable


@pytest.mark.asyncio
async def test_tiktok_and_pancake_chat_senders_offline_contracts() -> None:
    def tt_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-tts-access-token") == "tt_tok"
        assert "sign" in request.url.params
        return httpx.Response(200, json={"code": 0, "data": {"message_id": "tt_out_9"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(tt_handler)) as client:
        tt = TikTokChatSender(client=client)
        res = await tt.send_marketplace(
            env="sandbox",
            app_key="ak",
            app_secret="as",
            shop_cipher="TTP_cipher",
            access_token="tt_tok",
            recipient_id="conv_1:buyer_1",
            text="Chào anh/chị ạ",
        )
        assert res.ok and res.provider_message_id == "tt_out_9"

    def pk_handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params.get("page_access_token") == "pk_tok"
        body = json.loads(request.content.decode("utf-8"))
        assert body["action"] == "reply_inbox"
        return httpx.Response(200, json={"success": True, "data": {"id": "pk_out_3"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(pk_handler)) as client:
        pk = PancakeChatSender(client=client)
        res_pk = await pk.send_marketplace(
            page_id="pk_page_1",
            page_access_token="pk_tok",
            recipient_id="pk_conv_2:cust_1",
            text="Shop hỗ trợ ngay ạ",
        )
        assert res_pk.ok and res_pk.provider_message_id == "pk_out_3"
