"""Nhân viên xử lý phiếu đặt hàng (thiết kế 03 O3): danh sách, sửa, xác nhận, hủy, hết hạn."""

import json
from uuid import uuid4

from sqlalchemy import text

from app.modules.knowledge.domain.catalog_csv import parse_catalog_csv
from app.modules.knowledge.infrastructure.catalog import import_catalog
from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.infrastructure.repository import (
    OrderRequest,
    current_flow,
    publish_flow,
    save_request,
)
from app.modules.orders.infrastructure.staff_actions import expire_and_purge

from .test_staff_api import CSRF, inbound, logged_in

CATALOG = (
    "sku,name,description,price_vnd,size,color,stock\n"
    "AK-02,Áo khoác gió,,350000,M,đen,5\n"
    "AK-02,Áo khoác gió,,350000,L,đen,0\n"
)
PHONE = "0912345678"


async def shop_with_request(app_client, session_factory, visitor="v1"):
    """Shop có quy trình đặt hàng và một phiếu đang thu thập (thiếu địa chỉ)."""
    client, ctx, uid, conn = await logged_in(
        lambda: app_client("https://api.test"), session_factory, role="owner"
    )
    conv = (
        await inbound(session_factory, ctx, conn, "em muốn đặt áo khoác gió", visitor)
    ).conversation_id
    async with session_factory() as s, s.begin():
        await import_catalog(s, ctx.tenant_id, parse_catalog_csv(CATALOG))
        item_id = (
            await s.execute(
                text("SELECT id FROM catalog_items WHERE tenant_id = :t"), {"t": ctx.tenant_id}
            )
        ).scalar_one()
        await publish_flow(s, ctx.tenant_id, OrderFlowConfig(), None)
        flow = await current_flow(s, ctx.tenant_id)
        req = OrderRequest(
            id=None,
            items=[
                {
                    "catalog_item_id": str(item_id),
                    "sku": "AK-02",
                    "name": "Áo khoác gió",
                    "unit_price_vnd": 350000,
                    "options": ["M đen"],
                    "needs_variant": False,
                    "variant": "M đen",
                    "quantity": 1,
                }
            ],
            customer={"name": "Lan", "phone": PHONE},
            unverified=["name"],
            missing=["address"],
        )
        await save_request(
            s, ctx.tenant_id, conv, flow_release_id=flow.id, channel="webchat", req=req
        )
    return client, ctx, conv, req.id


async def test_list_masks_phone_and_detail_shows_it_with_current_stock(app_client, session_factory):
    client, _, _, rid = await shop_with_request(app_client, session_factory)
    [item] = (await client.get("/api/v1/order-requests")).json()["items"]
    assert item["status"] == "collecting" and item["customer"]["phone"] == "0912…678"
    assert item["missing"] == ["address"] and item["subtotal_vnd"] == 350000
    detail = (await client.get(f"/api/v1/order-requests/{rid}")).json()
    assert detail["customer"]["phone"] == PHONE
    assert detail["items"][0]["stock_now"] == 5


async def test_edit_then_confirm_closes_the_ticket_and_records_a_signal(
    app_client, session_factory
):
    client, ctx, conv, rid = await shop_with_request(app_client, session_factory)
    r = await client.patch(
        f"/api/v1/order-requests/{rid}",
        json={"customer": {"address": "12 Lê Lợi, Q1", "name": "Lan Anh"}},
        headers=CSRF,
    )
    body = r.json()
    assert body["status"] == "ready" and body["missing"] == []
    assert body["unverified"] == [] and body["staff_edited"] == ["address", "name"]
    bad = await client.patch(
        f"/api/v1/order-requests/{rid}", json={"customer": {"phone": "123"}}, headers=CSRF
    )
    assert bad.status_code == 422

    async with session_factory() as s:
        handoff = (
            await s.execute(
                text(
                    "SELECT status, order_request_id FROM handoff_requests "
                    "WHERE conversation_id = :c"
                ),
                {"c": conv},
            )
        ).one()
    assert handoff == ("open", rid)  # vừa đủ thông tin ⇒ ticket đơn hàng

    assert (await client.post(f"/api/v1/order-requests/{rid}/confirm", headers=CSRF)).json()["ok"]
    again = await client.post(f"/api/v1/order-requests/{rid}/confirm", headers=CSRF)
    assert again.status_code == 409
    async with session_factory() as s:
        status = (
            await s.execute(
                text("SELECT status FROM handoff_requests WHERE conversation_id = :c"), {"c": conv}
            )
        ).scalar_one()
        [signal] = (
            await s.execute(
                text(
                    "SELECT payload FROM learning_signals "
                    "WHERE kind = 'order_confirmed' AND tenant_id = :t"
                ),
                {"t": ctx.tenant_id},
            )
        ).scalars()
    assert status == "resolved"
    assert signal["staff_edited"] == ["address", "name"] and signal["channel"] == "webchat"
    assert PHONE not in json.dumps(signal) and "Lê Lợi" not in json.dumps(
        signal, ensure_ascii=False
    )
    assert (await client.get("/api/v1/order-requests")).json()["items"] == []
    done = (await client.get("/api/v1/order-requests?status=confirmed")).json()["items"]
    assert [d["id"] for d in done] == [str(rid)]


async def test_cancel_and_tenant_isolation(app_client, session_factory):
    client, _, _, rid = await shop_with_request(app_client, session_factory)
    other, *_ = await logged_in(
        lambda: app_client("https://api.test"), session_factory, role="owner"
    )
    assert (await other.get(f"/api/v1/order-requests/{rid}")).status_code == 404
    assert (
        await other.post(f"/api/v1/order-requests/{rid}/cancel", headers=CSRF)
    ).status_code == 409
    assert (await client.post(f"/api/v1/order-requests/{rid}/cancel", headers=CSRF)).json()["ok"]
    assert (
        await client.patch(f"/api/v1/order-requests/{rid}", json={"quantity": 2}, headers=CSRF)
    ).status_code == 409


async def test_abandoned_requests_expire_and_personal_data_is_purged(app_client, session_factory):
    _, ctx, _, rid = await shop_with_request(app_client, session_factory)
    async with session_factory() as s, s.begin():
        await s.execute(
            text(
                "UPDATE order_requests SET updated_at = now() - interval '73 hours' WHERE id = :id"
            ),
            {"id": rid},
        )
        assert (await expire_and_purge(s))["expired"] >= 1
        await s.execute(
            text("UPDATE order_requests SET closed_at = now() - interval '31 days' WHERE id = :id"),
            {"id": rid},
        )
        await expire_and_purge(s)
        row = (
            await s.execute(
                text(
                    "SELECT status, customer_fields, pii_purged_at, items FROM order_requests "
                    "WHERE id = :id"
                ),
                {"id": rid},
            )
        ).one()
    assert row.status == "expired" and row.customer_fields == {} and row.pii_purged_at
    assert row.items[0]["sku"] == "AK-02"  # phần không phải dữ liệu cá nhân giữ để thống kê


async def test_link_requests_left_ready_also_expire(app_client, session_factory):
    _, _, _, rid = await shop_with_request(app_client, session_factory)
    async with session_factory() as s, s.begin():
        await s.execute(
            text(
                "UPDATE order_requests SET status = 'ready', destination = 'product_link', "
                "updated_at = now() - interval '73 hours' WHERE id = :id"
            ),
            {"id": rid},
        )
        await expire_and_purge(s)
        status = (
            await s.execute(text("SELECT status FROM order_requests WHERE id = :id"), {"id": rid})
        ).scalar_one()
    assert status == "expired"


async def test_list_filters_by_conversation_id_and_isolates_tenants(app_client, session_factory):
    client, ctx, conv1, rid1 = await shop_with_request(app_client, session_factory)
    async with session_factory() as s:
        conn_id = (
            await s.execute(
                text("SELECT id FROM channel_connections WHERE tenant_id = :t"),
                {"t": ctx.tenant_id},
            )
        ).scalar_one()
        item_id = (
            await s.execute(
                text("SELECT id FROM catalog_items WHERE tenant_id = :t"), {"t": ctx.tenant_id}
            )
        ).scalar_one()
        flow = await current_flow(s, ctx.tenant_id)

    conv2 = (
        await inbound(session_factory, ctx, conn_id, "cho em đặt thêm áo", "v2")
    ).conversation_id
    conv_empty = (
        await inbound(session_factory, ctx, conn_id, "shop ở đâu ạ", "v3")
    ).conversation_id
    async with session_factory() as s, s.begin():
        req2 = OrderRequest(
            id=None,
            items=[
                {
                    "catalog_item_id": str(item_id),
                    "sku": "AK-02",
                    "name": "Áo khoác gió",
                    "unit_price_vnd": 350000,
                    "options": ["M đen"],
                    "needs_variant": False,
                    "variant": "M đen",
                    "quantity": 2,
                }
            ],
            customer={"name": "Minh", "phone": PHONE},
            unverified=["name"],
            missing=["address"],
        )
        rid2 = await save_request(
            s, ctx.tenant_id, conv2, flow_release_id=flow.id, channel="webchat", req=req2
        )

    r1 = (await client.get(f"/api/v1/order-requests?conversation_id={conv1}")).json()["items"]
    assert [i["id"] for i in r1] == [str(rid1)]

    r2 = (await client.get(f"/api/v1/order-requests?conversation_id={conv2}")).json()["items"]
    assert [i["id"] for i in r2] == [str(rid2)]

    assert (await client.get(f"/api/v1/order-requests?conversation_id={conv_empty}")).json()[
        "items"
    ] == []
    assert (await client.get(f"/api/v1/order-requests?conversation_id={uuid4()}")).json()[
        "items"
    ] == []

    other, *_ = await logged_in(
        lambda: app_client("https://api.test"), session_factory, role="agent"
    )
    assert (await other.get(f"/api/v1/order-requests?conversation_id={conv1}")).json()[
        "items"
    ] == []


async def test_oms_lite_version_conflict_snapshot_and_marketplace_redirect(
    app_client, session_factory
):
    client, ctx, conv, rid = await shop_with_request(app_client, session_factory)
    detail = (await client.get(f"/api/v1/order-requests/{rid}")).json()
    v1 = detail["version"]

    # Sai expected_version ⇒ 409 version_conflict
    stale_patch = await client.patch(
        f"/api/v1/order-requests/{rid}",
        json={"customer": {"address": "12 Lê Lợi"}, "expected_version": v1 + 1},
        headers=CSRF,
    )
    assert stale_patch.status_code == 409

    # Sửa đúng version và chốt đơn ⇒ khóa snapshot giá & audit log
    edited = (
        await client.patch(
            f"/api/v1/order-requests/{rid}",
            json={"customer": {"address": "12 Lê Lợi"}, "expected_version": v1},
            headers=CSRF,
        )
    ).json()
    assert edited["version"] > v1

    confirmed = (
        await client.post(
            f"/api/v1/order-requests/{rid}/confirm",
            json={"expected_version": edited["version"], "payment_method": "cod"},
            headers=CSRF,
        )
    ).json()
    assert confirmed["ok"] is True
    assert confirmed["order"]["price_snapshot"]["subtotal_minor"] == 350000
    assert confirmed["order"]["price_snapshot"]["payment_method"] == "cod"
    assert [e["action"] for e in confirmed["order"]["audit_events"]][:2] == [
        "confirmed",
        "edited",
    ]

    # Tạo đơn thứ 2 dạng marketplace_link ⇒ /confirm bị chặn 422, /redirect ⇒ redirected_external
    async with session_factory() as s:
        conn_id = (
            await s.execute(
                text("SELECT id FROM channel_connections WHERE tenant_id = :t"),
                {"t": ctx.tenant_id},
            )
        ).scalar_one()
        item_id = (
            await s.execute(
                text("SELECT id FROM catalog_items WHERE tenant_id = :t"), {"t": ctx.tenant_id}
            )
        ).scalar_one()
        flow = await current_flow(s, ctx.tenant_id)
    conv2 = (
        await inbound(session_factory, ctx, conn_id, "cho link shopee áo này", "v-mkt")
    ).conversation_id
    async with session_factory() as s, s.begin():
        req2 = OrderRequest(
            id=None,
            items=[
                {
                    "catalog_item_id": str(item_id),
                    "sku": "AK-02",
                    "name": "Áo khoác gió",
                    "unit_price_vnd": 350000,
                    "quantity": 1,
                    "url": "https://shopee.vn/ao-khoac-gio",
                }
            ],
            customer={},
            missing=[],
            destination="marketplace_link",
        )
        rid2 = await save_request(
            s, ctx.tenant_id, conv2, flow_release_id=flow.id, channel="webchat", req=req2
        )

    blocked = await client.post(f"/api/v1/order-requests/{rid2}/confirm", headers=CSRF)
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "use_external_redirect"

    redir = await client.post(f"/api/v1/order-requests/{rid2}/redirect", headers=CSRF)
    assert redir.status_code == 200
    assert redir.json()["order"]["status"] == "redirected_external"
    assert redir.json()["order"]["external_url"] == "https://shopee.vn/ao-khoac-gio"
