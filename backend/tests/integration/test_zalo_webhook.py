"""Kiểm thử webhook Zalo OA (O5): xác minh MAC SHA-256, chống trùng msg_id, không ghi DB khi lỗi."""

import hashlib
import json
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.shared.infrastructure.crypto import encrypt_json

from .factories import make_tenant

TEST_CRED_KEY = Fernet.generate_key().decode("ascii")
OA_ID = "3829104756123"
APP_ID = "998877665544"
OA_SECRET_KEY = "zalo-oa-secret-key-abc123"
ACCESS_TOKEN = "zalo-access-token-initial"
REFRESH_TOKEN = "zalo-refresh-token-initial"


@pytest.fixture
async def zalo_client(app_client):
    return await app_client("https://api.test", channel_credentials_key=TEST_CRED_KEY)


async def _seed_zalo_connection(
    session_factory,
    *,
    oa_id: str = OA_ID,
    app_id: str = APP_ID,
    status: str = "active",
    tenant_status: str = "active",
):
    encrypted = encrypt_json(
        {
            "app_id": app_id,
            "oa_secret_key": OA_SECRET_KEY,
            "access_token": ACCESS_TOKEN,
            "refresh_token": REFRESH_TOKEN,
        },
        TEST_CRED_KEY,
    )
    async with session_factory() as s, s.begin():
        ctx = await make_tenant(s)
        if tenant_status != "active":
            await s.execute(
                text("UPDATE tenants SET status = :st WHERE id = :t"),
                {"st": tenant_status, "t": ctx.tenant_id},
            )
        conn_id = uuid4()
        await s.execute(
            text(
                "INSERT INTO channel_connections "
                "(id, tenant_id, provider, external_account_id, status, config, "
                " credentials_encrypted) "
                "VALUES (:id, :t, 'zalo_oa', :ext, :st, '{}'::jsonb, :cred)"
            ),
            {
                "id": conn_id,
                "t": ctx.tenant_id,
                "ext": oa_id,
                "st": status,
                "cred": encrypted,
            },
        )
    return ctx, conn_id


def _sign(raw_body: bytes, *, app_id: str = APP_ID, timestamp: str = "1732680000000") -> str:
    digest = hashlib.sha256(
        f"{app_id}{raw_body.decode('utf-8')}{timestamp}{OA_SECRET_KEY}".encode()
    ).hexdigest()
    return f"mac={digest}"


def _zalo_text_payload(
    *,
    oa_id: str = OA_ID,
    app_id: str = APP_ID,
    sender_id: str = "zalo_user_1",
    msg_id: str = "z_mid_1",
    text_: str = "Chào shop trên Zalo ạ!",
    timestamp: str = "1732680000000",
) -> dict:
    return {
        "app_id": app_id,
        "sender": {"id": sender_id},
        "recipient": {"id": oa_id},
        "event_name": "user_send_text",
        "timestamp": timestamp,
        "message": {"msg_id": msg_id, "text": text_},
    }


async def test_zalo_webhook_valid_creates_conversation_and_deduplicates(
    zalo_client, session_factory
):
    ctx, conn_id = await _seed_zalo_connection(session_factory)
    payload = _zalo_text_payload(msg_id="z_mid_dedup_1")
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "X-ZEvent-Signature": _sign(raw),
    }

    first = await zalo_client.post("/webhooks/zalo", content=raw, headers=headers)
    assert first.status_code == 200
    assert first.json() == {"ok": True, "received": 1}

    # Gửi lại cùng msg_id -> idempotent, không tạo thêm tin nhắn.
    retry = await zalo_client.post("/webhooks/zalo", content=raw, headers=headers)
    assert retry.status_code == 200
    assert retry.json() == {"ok": True, "received": 1}

    async with session_factory() as s:
        msgs = (
            await s.execute(
                text(
                    "SELECT m.content, m.external_message_id, cc.provider "
                    "FROM messages m "
                    "JOIN channel_connections cc ON cc.id = m.channel_connection_id "
                    "WHERE m.tenant_id = :t AND m.channel_connection_id = :cid"
                ),
                {"t": ctx.tenant_id, "cid": conn_id},
            )
        ).all()
    assert len(msgs) == 1
    assert msgs[0].content == "Chào shop trên Zalo ạ!"
    assert msgs[0].external_message_id == "z_mid_dedup_1"
    assert msgs[0].provider == "zalo_oa"


async def test_zalo_webhook_rejects_bad_signature_or_disabled_oa(zalo_client, session_factory):
    ctx, _ = await _seed_zalo_connection(session_factory, oa_id="oa_active_1")
    await _seed_zalo_connection(session_factory, oa_id="oa_disabled_1", status="disabled")

    payload = _zalo_text_payload(oa_id="oa_active_1")
    raw = json.dumps(payload).encode("utf-8")

    # Thiếu header chữ ký
    missing = await zalo_client.post(
        "/webhooks/zalo", content=raw, headers={"Content-Type": "application/json"}
    )
    assert missing.status_code == 403

    # Sai chữ ký
    bad_sig = await zalo_client.post(
        "/webhooks/zalo",
        content=raw,
        headers={"Content-Type": "application/json", "X-ZEvent-Signature": "mac=deadbeef"},
    )
    assert bad_sig.status_code == 403

    # OA bị disabled
    disabled_payload = _zalo_text_payload(oa_id="oa_disabled_1")
    disabled_raw = json.dumps(disabled_payload).encode("utf-8")
    disabled_resp = await zalo_client.post(
        "/webhooks/zalo",
        content=disabled_raw,
        headers={
            "Content-Type": "application/json",
            "X-ZEvent-Signature": _sign(disabled_raw),
        },
    )
    assert disabled_resp.status_code == 403

    # Không ghi bất kỳ tin nhắn nào vào DB
    async with session_factory() as s:
        count = (
            await s.execute(
                text("SELECT count(*) FROM messages WHERE tenant_id = :t"),
                {"t": ctx.tenant_id},
            )
        ).scalar_one()
    assert count == 0


async def test_zalo_webhook_ignores_non_text_events_with_valid_signature(
    zalo_client, session_factory
):
    await _seed_zalo_connection(session_factory, oa_id="oa_follow_1")
    follow_payload = {
        "app_id": APP_ID,
        "oa_id": "oa_follow_1",
        "event_name": "follow",
        "timestamp": "1732680000000",
        "follower": {"id": "zalo_user_99"},
    }
    raw = json.dumps(follow_payload).encode("utf-8")
    resp = await zalo_client.post(
        "/webhooks/zalo",
        content=raw,
        headers={"Content-Type": "application/json", "X-ZEvent-Signature": _sign(raw)},
    )
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "received": 0}
