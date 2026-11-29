"""Integration tests: xóa dữ liệu cá nhân khách hàng (Phase 2 PR 5, §16.8)."""

from uuid import uuid4

from sqlalchemy import text

from app.modules.conversation_policy.infrastructure.handoffs import open_handoff
from app.modules.customer.infrastructure.erasure import ERASED_CUSTOMER_NAME, ERASED_PLACEHOLDER
from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.infrastructure.repository import current_flow, publish_flow

from .test_staff_api import CSRF, inbound, logged_in


async def test_agent_cannot_erase_customer_pii(app_client, session_factory):
    agent_client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="agent"
    )
    msg = await inbound(session_factory, ctx, conn, visitor="v_pii_agent")
    async with session_factory() as s:
        customer_id = (
            await s.execute(
                text("SELECT customer_id FROM conversations WHERE id = :c"),
                {"c": msg.conversation_id},
            )
        ).scalar_one()
    forbidden = await agent_client.post(f"/api/v1/customers/{customer_id}/erase-pii", headers=CSRF)
    assert forbidden.status_code == 403


async def test_owner_erases_customer_pii(app_client, session_factory):
    owner_client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg = await inbound(session_factory, ctx, conn, visitor="v_pii")
    cid = msg.conversation_id

    async with session_factory() as s, s.begin():
        customer_id = (
            await s.execute(text("SELECT customer_id FROM conversations WHERE id = :c"), {"c": cid})
        ).scalar_one()
        await s.execute(
            text("UPDATE customers SET display_name = 'Nguyễn Văn Bí Mật' WHERE id = :id"),
            {"id": customer_id},
        )
        hid, _ = await open_handoff(s, ctx.tenant_id, cid, source="customer_button", reason="SĐT")
        await s.execute(
            text(
                "UPDATE handoff_requests SET summary = 'Khách tên A SĐT 0912345678' WHERE id = :id"
            ),
            {"id": hid},
        )
        await publish_flow(s, ctx.tenant_id, OrderFlowConfig(), uuid4())
        flow_rel = await current_flow(s, ctx.tenant_id)
        assert flow_rel is not None
        await s.execute(
            text(
                "INSERT INTO order_requests (id, tenant_id, conversation_id, flow_release_id, "
                "status, channel, destination, items, subtotal_vnd, customer_fields, "
                "missing_fields, created_by) "
                "VALUES (:id, :t, :c, :fr, 'ready', 'webchat', 'staff_confirms', '[]'::jsonb, 0, "
                '\'{"name": "A", "phone": "0912345678"}\'::jsonb, ARRAY[]::text[], \'bot\')'
            ),
            {"id": uuid4(), "t": ctx.tenant_id, "c": cid, "fr": flow_rel.id},
        )

    res = await owner_client.post(f"/api/v1/customers/{customer_id}/erase-pii", headers=CSRF)
    assert res.status_code == 200
    body = res.json()
    assert body["conversations_closed"] == 1
    assert body["messages_erased"] == 1
    assert body["orders_purged"] == 1

    async with session_factory() as s:
        name = (
            await s.execute(
                text("SELECT display_name FROM customers WHERE id = :id"), {"id": customer_id}
            )
        ).scalar_one()
        conv = (
            await s.execute(
                text("SELECT status, last_message_preview FROM conversations WHERE id = :c"),
                {"c": cid},
            )
        ).one()
        msg_content = (
            await s.execute(
                text("SELECT content FROM messages WHERE conversation_id = :c"), {"c": cid}
            )
        ).scalar_one()
        handoff = (
            await s.execute(
                text("SELECT status, summary, reason FROM handoff_requests WHERE id = :id"),
                {"id": hid},
            )
        ).one()
        order = (
            await s.execute(
                text(
                    "SELECT customer_fields, pii_purged_at FROM order_requests "
                    "WHERE conversation_id = :c"
                ),
                {"c": cid},
            )
        ).one()

    assert name == ERASED_CUSTOMER_NAME
    assert conv == ("closed", ERASED_PLACEHOLDER)
    assert msg_content == ERASED_PLACEHOLDER
    assert handoff == ("resolved", None, None)
    assert order[0] == {} and order[1] is not None


async def test_other_tenant_cannot_erase_customer_pii(app_client, session_factory):
    _, ctx_a, _, conn_a = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg = await inbound(session_factory, ctx_a, conn_a, visitor="v_iso_pii")
    async with session_factory() as s:
        customer_id = (
            await s.execute(
                text("SELECT customer_id FROM conversations WHERE id = :c"),
                {"c": msg.conversation_id},
            )
        ).scalar_one()

    client_b, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    r = await client_b.post(f"/api/v1/customers/{customer_id}/erase-pii", headers=CSRF)
    assert r.status_code == 404
