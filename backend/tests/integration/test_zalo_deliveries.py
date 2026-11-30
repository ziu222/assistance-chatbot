"""Kiểm thử `DeliveryWorker` cho Zalo OA: gửi thành công, auto-refresh -216 và dừng khi -230."""

from datetime import UTC, datetime
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import text

from app.modules.integration.infrastructure.zalo import connections as zalo_connections
from app.modules.outbound.infrastructure.deliveries import DeliveryWorker, enqueue_delivery
from app.modules.outbound.infrastructure.zalo_sender import ZaloOASender
from app.shared.infrastructure.crypto import encrypt_json

from .factories import make_tenant

TEST_CRED_KEY = Fernet.generate_key().decode("ascii")


async def _seed_zalo_delivery(session_factory, *, access_token: str = "old_at_12345678"):
    encrypted = encrypt_json(
        {
            "app_id": "app_zalo_1",
            "oa_secret_key": "secret_key_12345678",
            "access_token": access_token,
            "refresh_token": "old_rt_12345678",
        },
        TEST_CRED_KEY,
    )
    async with session_factory() as s, s.begin():
        ctx = await make_tenant(s)
        conn_id = uuid4()
        cust_id = uuid4()
        conv_id = uuid4()
        msg_id = uuid4()
        now = datetime.now(UTC)
        await s.execute(
            text(
                "INSERT INTO channel_connections "
                "(id, tenant_id, provider, external_account_id, status, config, "
                " credentials_encrypted) "
                "VALUES (:id, :t, 'zalo_oa', :ext, 'active', '{}'::jsonb, :cred)"
            ),
            {"id": conn_id, "t": ctx.tenant_id, "ext": f"oa_{conn_id.hex[:8]}", "cred": encrypted},
        )
        await s.execute(
            text("INSERT INTO customers (id, tenant_id, display_name) VALUES (:id, :t, 'Khách')"),
            {"id": cust_id, "t": ctx.tenant_id},
        )
        await s.execute(
            text(
                "INSERT INTO conversations "
                "(id, tenant_id, channel_connection_id, customer_id, status, handling, "
                " last_sequence, last_message_at) "
                "VALUES (:id, :t, :conn, :cust, 'open', 'bot', 1, :at)"
            ),
            {"id": conv_id, "t": ctx.tenant_id, "conn": conn_id, "cust": cust_id, "at": now},
        )
        await s.execute(
            text(
                "INSERT INTO messages "
                "(id, tenant_id, channel_connection_id, conversation_id, external_message_id, "
                " direction, sender_type, content, status, sequence, occurred_at) "
                "VALUES (:id, :t, :conn, :conv, :ext, 'outbound', 'human', 'Chào bạn!', "
                " 'sent', 1, :at)"
            ),
            {
                "id": msg_id,
                "t": ctx.tenant_id,
                "conn": conn_id,
                "conv": conv_id,
                "ext": f"staff:{msg_id}",
                "at": now,
            },
        )
        await enqueue_delivery(
            s,
            tenant_id=ctx.tenant_id,
            message_id=msg_id,
            connection_id=conn_id,
            provider="zalo_oa",
            recipient_external_id="zalo_user_99",
            content="Chào bạn!",
        )
    return ctx.tenant_id, conn_id, msg_id


async def test_zalo_delivery_refreshes_token_on_minus_216_and_persists_new_pair(session_factory):
    tenant_id, conn_id, msg_id = await _seed_zalo_delivery(session_factory)
    calls: list[tuple[str, str | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v3.0/oa/message/cs":
            token = request.headers.get("access_token")
            calls.append(("send", token))
            if token == "old_at_12345678":
                return httpx.Response(200, json={"error": -216, "message": "Token expired"})
            return httpx.Response(
                200, json={"error": 0, "message": "Success", "data": {"message_id": "z_ok_1"}}
            )
        if request.url.path == "/v4/oa/access_token":
            calls.append(("refresh", request.headers.get("secret_key")))
            return httpx.Response(
                200,
                json={"access_token": "fresh_at_999999", "refresh_token": "fresh_rt_999999"},
            )
        raise AssertionError(f"Unexpected URL: {request.url}")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        sender = ZaloOASender("https://openapi.zalo.me", "https://oauth.zaloapp.com", client=http)
        worker = DeliveryWorker(session_factory, TEST_CRED_KEY, {"zalo_oa": sender})
        processed = await worker.run_once()

    assert processed == 1
    assert calls == [
        ("send", "old_at_12345678"),
        ("refresh", "secret_key_12345678"),
        ("send", "fresh_at_999999"),
    ]

    async with session_factory() as s:
        row = (
            await s.execute(
                text(
                    "SELECT status, provider_message_id, last_error FROM outbound_deliveries "
                    "WHERE tenant_id = :t AND message_id = :m"
                ),
                {"t": tenant_id, "m": msg_id},
            )
        ).one()
        conn = await zalo_connections.by_connection_id(s, tenant_id, conn_id, TEST_CRED_KEY)

    assert row.status == "delivered"
    assert row.provider_message_id == "z_ok_1"
    assert row.last_error is None
    assert conn is not None
    assert conn.access_token == "fresh_at_999999"
    assert conn.refresh_token == "fresh_rt_999999"


async def test_zalo_delivery_stops_immediately_on_non_retryable_minus_230(session_factory):
    tenant_id, _, msg_id = await _seed_zalo_delivery(session_factory)

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": -230, "message": "User not interacted"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        sender = ZaloOASender("https://openapi.zalo.me", "https://oauth.zaloapp.com", client=http)
        worker = DeliveryWorker(session_factory, TEST_CRED_KEY, {"zalo_oa": sender})
        processed = await worker.run_once()

    assert processed == 1
    async with session_factory() as s:
        row = (
            await s.execute(
                text(
                    "SELECT status, last_error FROM outbound_deliveries "
                    "WHERE tenant_id = :t AND message_id = :m"
                ),
                {"t": tenant_id, "m": msg_id},
            )
        ).one()
    assert row.status == "failed"
    assert row.last_error == "zalo_error_-230"
