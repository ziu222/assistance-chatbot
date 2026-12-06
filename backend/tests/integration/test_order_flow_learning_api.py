"""Integration tests: học quy trình đặt hàng từ `order_confirmed` (Mục D.1, thiết kế 03 §4.3)."""

from uuid import uuid4

from sqlalchemy import text

from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.infrastructure.repository import (
    OrderRequest,
    current_flow,
    publish_flow,
    save_request,
)
from app.modules.orders.infrastructure.staff_actions import close_request, edit_request

from .test_staff_api import CSRF, inbound, logged_in


async def _seed_confirmed_order(
    session_factory,
    ctx,
    conn,
    actor_id,
    *,
    visitor: str,
    add_delivery_time: bool = False,
    missing_address: bool = False,
) -> None:
    msg = await inbound(session_factory, ctx, conn, visitor=visitor)
    async with session_factory() as s, s.begin():
        flow = await current_flow(s, ctx.tenant_id)
        if flow is None:
            await publish_flow(s, ctx.tenant_id, OrderFlowConfig(), actor_id)
            flow = await current_flow(s, ctx.tenant_id)
        assert flow is not None
        cust = {"name": "Lan", "phone": "0912345678"}
        if not missing_address:
            cust["address"] = "12 Nguyễn Huệ"
        req = OrderRequest(
            id=None,
            items=[
                {
                    "sku": "AO-01",
                    "name": "Áo thun",
                    "unit_price_vnd": 150000,
                    "variant": "M",
                    "quantity": 1,
                }
            ],
            customer=cust,
            unverified=[],
            missing=["address"] if missing_address else [],
        )
        rid = await save_request(
            s,
            ctx.tenant_id,
            msg.conversation_id,
            flow_release_id=flow.id,
            channel="webchat",
            req=req,
        )
        if add_delivery_time:
            await edit_request(
                s,
                ctx.tenant_id,
                rid,
                customer={"delivery_time": "Chiều mai 15h"},
                quantity=None,
                variant=None,
            )
        ok = await close_request(s, ctx.tenant_id, rid, "confirm", actor_id)
        assert ok


async def test_learning_suggestions_and_apply_lifecycle(app_client, session_factory):
    client, ctx, user_id, conn = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )

    # Confirm 5 orders where staff consistently adds `delivery_time`
    for i in range(5):
        await _seed_confirmed_order(
            session_factory,
            ctx,
            conn,
            user_id,
            visitor=f"v_learn_{i}",
            add_delivery_time=(i < 4),  # 4/5 = 80% >= 60%
        )

    # Verify projected signal contains `filled_fields` with NO PII values
    async with session_factory() as s:
        payloads = list(
            (
                await s.execute(
                    text(
                        "SELECT payload FROM learning_signals "
                        "WHERE tenant_id = :t AND kind = 'order_confirmed'"
                    ),
                    {"t": ctx.tenant_id},
                )
            ).scalars()
        )
    assert len(payloads) == 5
    for p in payloads:
        assert "filled_fields" in p
        assert "0912345678" not in str(p)
        assert "Chiều mai" not in str(p)

    # GET learning-suggestions returns add_field(delivery_time)
    res = await client.get("/api/v1/order-flow/learning-suggestions?days=7")
    assert res.status_code == 200
    body = res.json()
    assert body["confirmed_count"] == 5
    assert body["window_days"] == 7
    assert len(body["suggestions"]) == 1
    assert body["suggestions"][0]["action"] == "add_field"
    assert body["suggestions"][0]["field"] == "delivery_time"
    assert body["suggestions"][0]["count"] == 4
    assert body["suggestions"][0]["total"] == 5

    # Tenant isolation: another tenant sees 0 confirmed signals
    other_client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    other_res = await other_client.get("/api/v1/order-flow/learning-suggestions")
    assert other_res.status_code == 200
    assert other_res.json()["confirmed_count"] == 0
    assert other_res.json()["suggestions"] == []

    # POST apply publishes a new OrderFlow release containing delivery_time
    applied = await client.post(
        "/api/v1/order-flow/learning-suggestions/apply",
        json={"action": "add_field", "field": "delivery_time"},
        headers=CSRF,
    )
    assert applied.status_code == 200
    state = applied.json()
    assert "delivery_time" in state["config"]["required_fields"]
    assert state["current"] == 2

    # Suggestion disappears immediately after being applied
    after = await client.get("/api/v1/order-flow/learning-suggestions")
    assert after.status_code == 200
    assert after.json()["suggestions"] == []

    # Applying the same add_field again returns 422
    dup = await client.post(
        "/api/v1/order-flow/learning-suggestions/apply",
        json={"action": "add_field", "field": "delivery_time"},
        headers=CSRF,
    )
    assert dup.status_code == 422


async def test_agent_cannot_apply_learning_suggestion(app_client, session_factory):
    agent_client, ctx, _, _ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="agent"
    )
    async with session_factory() as s, s.begin():
        await publish_flow(s, ctx.tenant_id, OrderFlowConfig(), uuid4())

    # Agent can read suggestions (knowledge.read)
    read_res = await agent_client.get("/api/v1/order-flow/learning-suggestions")
    assert read_res.status_code == 200

    # Agent cannot apply (requires knowledge.manage)
    apply_res = await agent_client.post(
        "/api/v1/order-flow/learning-suggestions/apply",
        json={"action": "add_field", "field": "delivery_time"},
        headers=CSRF,
    )
    assert apply_res.status_code == 403
