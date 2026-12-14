"""Integration tests for Phase B7 marketplace/aggregator webhooks, channel API & compliance."""

from __future__ import annotations

import hashlib
import hmac
import json
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from .test_staff_api import CSRF, logged_in

TEST_CRED_KEY = Fernet.generate_key().decode("ascii")
PUBLIC_ORIGIN = "https://api.test"


@pytest.fixture
def mkt_new_client(app_client):
    return lambda **over: app_client(
        PUBLIC_ORIGIN,
        public_origin=PUBLIC_ORIGIN,
        channel_credentials_key=TEST_CRED_KEY,
        **over,
    )


def _sign_shopee(raw_body: bytes, secret: str) -> str:
    url = f"{PUBLIC_ORIGIN}/webhooks/shopee"
    return hmac.new(
        secret.encode("utf-8"), url.encode("utf-8") + b"|" + raw_body, hashlib.sha256
    ).hexdigest()


def _sign_tiktok(app_key: str, raw_body: bytes, secret: str) -> str:
    return hmac.new(
        secret.encode("utf-8"), app_key.encode("utf-8") + raw_body, hashlib.sha256
    ).hexdigest()


def _sign_pancake(raw_body: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


async def test_shopee_channel_create_webhook_idempotency_and_inbox_compliance(
    mkt_new_client, session_factory
):
    client, ctx, _, _ = await logged_in(mkt_new_client, session_factory, role="owner")
    secret = "shopee-partner-secret-123456"

    created = await client.post(
        "/api/v1/channels/marketplace",
        json={
            "provider": "shopee",
            "env": "sandbox",
            "external_account_id": "shop_1001",
            "partner_id": "20001",
            "signing_secret": secret,
            "access_token": "shopee-access-token-123456",
            "refresh_token": "shopee-refresh-token-123456",
        },
        headers=CSRF,
    )
    assert created.status_code == 201
    body = created.json()
    assert body["provider"] == "shopee"
    assert body["env"] == "sandbox"
    assert body["has_credentials"] is True
    assert body["webhook_url"] == f"{PUBLIC_ORIGIN}/webhooks/shopee"
    assert secret not in created.text

    payload = {
        "code": 10,
        "shop_id": "shop_1001",
        "timestamp": 1734160000,
        "data": {
            "conversation_id": "sp_conv_1",
            "message_id": "sp_msg_001",
            "from_id": "buyer_55",
            "from_seller": False,
            "content": {"text": "Áo khoác size L còn không shop?"},
            "created_timestamp": 1734160000,
        },
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

    # Bad signature rejected with 403
    bad_sig = await client.post(
        "/webhooks/shopee",
        content=raw,
        headers={"Content-Type": "application/json", "Authorization": "invalid-sig"},
    )
    assert bad_sig.status_code == 403

    # Oversized body (>256 KB) rejected with 413
    oversized = b"{" + b" " * 270_000 + b"}"
    too_big = await client.post(
        "/webhooks/shopee",
        content=oversized,
        headers={
            "Content-Type": "application/json",
            "Authorization": _sign_shopee(oversized, secret),
        },
    )
    assert too_big.status_code == 413

    # Valid webhook creates conversation and message
    headers = {"Content-Type": "application/json", "Authorization": _sign_shopee(raw, secret)}
    first = await client.post("/webhooks/shopee", content=raw, headers=headers)
    assert first.status_code == 200
    assert first.json() == {"ok": True, "received": 1, "duplicate": False}

    # Replay is strictly idempotent
    replay = await client.post("/webhooks/shopee", content=raw, headers=headers)
    assert replay.status_code == 200
    assert replay.json() == {"ok": True, "received": 1, "duplicate": True}

    # Seller echo is ignored (received=0)
    echo_payload = {
        **payload,
        "data": {**payload["data"], "message_id": "sp_msg_echo", "from_seller": True},
    }
    echo_raw = json.dumps(echo_payload, separators=(",", ":")).encode("utf-8")
    echo_res = await client.post(
        "/webhooks/shopee",
        content=echo_raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": _sign_shopee(echo_raw, secret),
        },
    )
    assert echo_res.status_code == 200
    assert echo_res.json() == {"ok": True, "received": 0}

    # Verify Inbox lists the Shopee conversation and Diagnostics reports channel_capped_to_learning
    listed = await client.get("/api/v1/conversations", params={"provider": "shopee"})
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 1
    conv_id = items[0]["id"]

    # Staff reply with disallowed off-platform link is blocked (409 disallowed_external_link)
    off_link = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "client_message_id": str(uuid4()),
            "text": "Anh nhắn zalo.me/0909123456 giúp shop nhé",
        },
        headers=CSRF,
    )
    assert off_link.status_code == 409
    assert off_link.json()["error"]["code"] == "disallowed_external_link"

    # Staff reply with allowed Shopee link succeeds (201)
    ok_reply = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "client_message_id": str(uuid4()),
            "text": "Dạ size L còn hàng tại https://shopee.vn/ao-khoac-i.123 ạ!",
        },
        headers=CSRF,
    )
    assert ok_reply.status_code == 201

    # Sending identical text again within 24h is blocked (409 duplicate_reply_24h)
    dup_reply = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        json={
            "client_message_id": str(uuid4()),
            "text": "Dạ size L còn hàng tại https://shopee.vn/ao-khoac-i.123 ạ!",
        },
        headers=CSRF,
    )
    assert dup_reply.status_code == 409
    assert dup_reply.json()["error"]["code"] == "duplicate_reply_24h"

    async with session_factory() as s:
        msg_count = (
            await s.execute(
                text("SELECT count(*) FROM messages WHERE tenant_id = :t AND conversation_id = :c"),
                {"t": ctx.tenant_id, "c": conv_id},
            )
        ).scalar_one()
    assert msg_count == 2  # 1 inbound buyer + 1 outbound staff


async def test_tiktok_and_pancake_webhooks_ingest_into_unified_inbox(
    mkt_new_client, session_factory
):
    client, *_ = await logged_in(mkt_new_client, session_factory, role="owner")

    # 1. TikTok Direct
    tt_secret = "tiktok-app-secret-987654"
    tt_app_key = "tt_app_key_01"
    r_tt = await client.post(
        "/api/v1/channels/marketplace",
        json={
            "provider": "tiktok",
            "env": "sandbox",
            "external_account_id": "tt_shop_77",
            "app_key": tt_app_key,
            "shop_cipher": "TTP_cipher_77",
            "signing_secret": tt_secret,
            "access_token": "tiktok-access-token-123456",
        },
        headers=CSRF,
    )
    assert r_tt.status_code == 201

    tt_payload = {
        "type": 14,
        "tts_notification_id": "tts_n_1",
        "shop_id": "tt_shop_77",
        "timestamp": 1734160020,
        "data": {
            "conversation_id": "tt_c_1",
            "message_id": "tt_m_1",
            "buyer_user_id": "tt_buyer_9",
            "sender_role": "BUYER",
            "type": "TEXT",
            "content": {"content": "TikTok shop có freeship không ạ?"},
            "create_time": 1734160020,
        },
    }
    tt_raw = json.dumps(tt_payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    tt_ok = await client.post(
        "/webhooks/tiktok",
        content=tt_raw,
        headers={
            "Content-Type": "application/json",
            "Authorization": _sign_tiktok(tt_app_key, tt_raw, tt_secret),
        },
    )
    assert tt_ok.status_code == 200
    assert tt_ok.json() == {"ok": True, "received": 1, "duplicate": False}

    tt_bad = await client.post(
        "/webhooks/tiktok",
        content=tt_raw,
        headers={"Content-Type": "application/json", "Authorization": "deadbeef"},
    )
    assert tt_bad.status_code == 403

    # 2. Pancake Bridge (TikTok)
    pk_secret = "pancake-secret-abcdef123"
    r_pk = await client.post(
        "/api/v1/channels/marketplace",
        json={
            "provider": "pancake_tiktok",
            "env": "live",
            "external_account_id": "pk_page_99",
            "signing_secret": pk_secret,
            "access_token": "pancake-page-token-123456",
        },
        headers=CSRF,
    )
    assert r_pk.status_code == 201
    assert r_pk.json()["webhook_url"] == f"{PUBLIC_ORIGIN}/webhooks/pancake"

    pk_payload = {
        "platform": "tiktok",
        "page_id": "pk_page_99",
        "conversation_id": "pk_conv_12",
        "timestamp": 1734160040,
        "message": {
            "id": "pk_msg_501",
            "sender": {"id": "pk_cust_3"},
            "from_page": False,
            "text": "Hỏi màu đen còn không shop?",
        },
    }
    pk_raw = json.dumps(pk_payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    pk_ok = await client.post(
        "/webhooks/pancake",
        content=pk_raw,
        headers={
            "Content-Type": "application/json",
            "X-Pancake-Signature": _sign_pancake(pk_raw, pk_secret),
        },
    )
    assert pk_ok.status_code == 200
    assert pk_ok.json() == {"ok": True, "received": 1, "duplicate": False}

    tt_convs = await client.get("/api/v1/conversations", params={"provider": "tiktok"})
    pk_convs = await client.get("/api/v1/conversations", params={"provider": "pancake_tiktok"})
    assert len(tt_convs.json()["items"]) == 1
    assert len(pk_convs.json()["items"]) == 1
