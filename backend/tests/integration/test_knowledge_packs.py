"""Gói kiến thức mẫu theo ngành hàng (Copy-on-Apply) và khóa chống placeholder chưa điền."""

import pytest

from .test_staff_api import CSRF, logged_in


@pytest.fixture
def new_client(app_client):
    return lambda **over: app_client("https://api.test", **over)


async def test_list_apply_idempotency_rbac_and_tenant_isolation(new_client, session_factory):
    owner, *_ = await logged_in(new_client, session_factory, role="owner")
    agent, *_ = await logged_in(new_client, session_factory, role="agent")

    # Cả owner và agent đều xem được danh sách gói mẫu.
    for client in (owner, agent):
        listed = await client.get("/api/v1/knowledge/packs")
        assert listed.status_code == 200
        ids = [p["id"] for p in listed.json()["items"]]
        assert ids == ["general_retail", "fashion", "cosmetics", "electronics_home"]

    # Agent không được áp dụng gói (chỉ owner/admin).
    forbidden = await agent.post(
        "/api/v1/knowledge/packs/general_retail/apply",
        json={"values": {}, "selected_keys": ["hours"]},
        headers=CSRF,
    )
    assert forbidden.status_code == 403

    # Gói không tồn tại -> 404; selected_keys sai -> 422.
    assert (
        await owner.post("/api/v1/knowledge/packs/unknown_pack/apply", json={}, headers=CSRF)
    ).status_code == 404
    assert (
        await owner.post(
            "/api/v1/knowledge/packs/general_retail/apply",
            json={"selected_keys": ["nonexistent_key"]},
            headers=CSRF,
        )
    ).status_code == 422

    # Áp dụng gói chỉ tạo bản nháp (draft) và không tự phát hành release.
    applied = await owner.post(
        "/api/v1/knowledge/packs/general_retail/apply",
        json={
            "values": {"gio_mo_cua": "8h30 - 21h30", "phi_ship_noi_thanh": "25.000đ"},
            "selected_keys": ["hours", "shipping_fee"],
        },
        headers=CSRF,
    )
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["pack_id"] == "general_retail"
    assert body["skipped"] == 0
    assert len(body["created"]) == 2
    assert all(e["status"] == "draft" for e in body["created"])
    assert "8h30 - 21h30" in body["created"][0]["answer"]
    assert "{{phi_ship_tinh}}" in body["created"][1]["answer"]

    releases = (await owner.get("/api/v1/knowledge/releases")).json()["items"]
    assert releases == []

    # Gọi lại cùng gói là idempotent (không tạo trùng).
    again = await owner.post(
        "/api/v1/knowledge/packs/general_retail/apply",
        json={"values": {}, "selected_keys": ["hours", "shipping_fee"]},
        headers=CSRF,
    )
    assert again.status_code == 200
    assert again.json()["created"] == []
    assert again.json()["skipped"] == 2

    # Cách ly tenant: tenant khác không thấy FAQ của owner và tự áp dụng độc lập được.
    other_owner, *_ = await logged_in(new_client, session_factory, role="owner")
    assert (await other_owner.get("/api/v1/knowledge/faqs")).json()["items"] == []
    other_apply = await other_owner.post(
        "/api/v1/knowledge/packs/general_retail/apply",
        json={"values": {}, "selected_keys": ["hours"]},
        headers=CSRF,
    )
    assert other_apply.status_code == 200
    assert len(other_apply.json()["created"]) == 1


async def test_placeholder_guard_blocks_approving_unfilled_entries(new_client, session_factory):
    owner, *_ = await logged_in(new_client, session_factory, role="owner")

    # Tạo thẳng FAQ approved còn placeholder -> bị chặn 422.
    direct = await owner.post(
        "/api/v1/knowledge/faqs",
        json={
            "question": "Giờ mở cửa?",
            "answer": "Shop mở {{gio_mo_cua}}",
            "status": "approved",
        },
        headers=CSRF,
    )
    assert direct.status_code == 422
    assert direct.json()["error"]["code"] == "unfilled_placeholders"

    # Áp dụng gói tạo draft còn placeholder, cố duyệt -> bị chặn 422.
    applied = await owner.post(
        "/api/v1/knowledge/packs/general_retail/apply",
        json={"values": {"phi_ship_noi_thanh": "25.000đ"}, "selected_keys": ["shipping_fee"]},
        headers=CSRF,
    )
    faq_id = applied.json()["created"][0]["id"]

    blocked = await owner.patch(
        f"/api/v1/knowledge/faqs/{faq_id}",
        json={"status": "approved"},
        headers=CSRF,
    )
    assert blocked.status_code == 422
    assert blocked.json()["error"]["code"] == "unfilled_placeholders"

    # Điền đủ thông tin thật rồi duyệt -> thành công và phát hành release.
    ok = await owner.patch(
        f"/api/v1/knowledge/faqs/{faq_id}",
        json={
            "answer": "Phí ship nội thành 25.000đ, tỉnh 35.000đ, freeship đơn từ 500.000đ.",
            "status": "approved",
        },
        headers=CSRF,
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "approved"
    assert len((await owner.get("/api/v1/knowledge/releases")).json()["items"]) == 1

    # Cố sửa lại mục đang approved thành có placeholder -> bị chặn 422.
    reintroduced = await owner.patch(
        f"/api/v1/knowledge/faqs/{faq_id}",
        json={"answer": "Phí ship {{phi_ship_noi_thanh}}"},
        headers=CSRF,
    )
    assert reintroduced.status_code == 422
    assert reintroduced.json()["error"]["code"] == "unfilled_placeholders"
