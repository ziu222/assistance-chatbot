"""Integration tests: đóng / mở lại hội thoại (Phase 2 PR 4)."""

from uuid import uuid4

from sqlalchemy import text

from app.modules.conversation_policy.infrastructure.handoffs import open_handoff

from .test_staff_api import CSRF, inbound, logged_in


async def test_close_and_reopen_conversation(app_client, session_factory):
    client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="agent"
    )
    msg = await inbound(session_factory, ctx, conn, visitor="v_close")
    cid = msg.conversation_id

    async with session_factory() as s, s.begin():
        await open_handoff(s, ctx.tenant_id, cid, source="customer_button")

    closed = await client.post(f"/api/v1/conversations/{cid}/close", headers=CSRF)
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert closed.json()["closed_at"] is not None

    # Ticket đang mở tự động chuyển sang resolved.
    assert (await client.get("/api/v1/handoffs")).json()["items"] == []

    # Không gửi được tin khi hội thoại đang đóng.
    blocked = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"client_message_id": str(uuid4()), "text": "hello"},
        headers=CSRF,
    )
    assert blocked.status_code == 409

    # Lọc theo status hoạt động chính xác.
    open_list = (await client.get("/api/v1/conversations?status=open")).json()["items"]
    closed_list = (await client.get("/api/v1/conversations?status=closed")).json()["items"]
    assert [c["id"] for c in open_list] == []
    assert [c["id"] for c in closed_list] == [str(cid)]

    # Mở lại cho phép trả lời bình thường.
    reopened = await client.post(f"/api/v1/conversations/{cid}/reopen", headers=CSRF)
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"
    assert reopened.json()["closed_at"] is None
    sent = await client.post(
        f"/api/v1/conversations/{cid}/messages",
        json={"client_message_id": str(uuid4()), "text": "chào bạn"},
        headers=CSRF,
    )
    assert sent.status_code == 201


async def test_inbound_after_close_creates_new_conversation(app_client, session_factory):
    client, ctx, _, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="agent"
    )
    first = await inbound(session_factory, ctx, conn, visitor="v_reopen_in")
    assert (
        await client.post(f"/api/v1/conversations/{first.conversation_id}/close", headers=CSRF)
    ).status_code == 200

    second = await inbound(session_factory, ctx, conn, visitor="v_reopen_in")
    assert second.conversation_id != first.conversation_id

    async with session_factory() as s:
        events = (
            await s.execute(
                text(
                    "SELECT event_type FROM outbox_events "
                    "WHERE aggregate_id = :c AND event_type = 'conversation.updated'"
                ),
                {"c": first.conversation_id},
            )
        ).all()
    assert len(events) == 1


async def test_other_tenant_cannot_close_conversation(app_client, session_factory):
    _, ctx_a, _, conn_a = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    msg = await inbound(session_factory, ctx_a, conn_a, visitor="v_iso")

    client_b, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    r = await client_b.post(f"/api/v1/conversations/{msg.conversation_id}/close", headers=CSRF)
    assert r.status_code == 404
