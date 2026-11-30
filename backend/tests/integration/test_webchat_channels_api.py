"""Integration tests: tạo và cập nhật cấu hình Widget Webchat qua `/api/v1/channels` (PR 7)."""

from .test_staff_api import CSRF, logged_in


async def test_create_and_update_webchat_widget_updates_csp_immediately(
    app_client, session_factory
):
    client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )

    created = await client.post(
        "/api/v1/channels/webchat",
        json={
            "allowed_origins": ["https://shop-a.vn/", "http://localhost:5500"],
            "greeting": "Chào bạn đến Shop A!",
            "privacy_url": "https://shop-a.vn/privacy",
        },
        headers=CSRF,
    )
    assert created.status_code == 201
    ch = created.json()
    assert ch["provider"] == "webchat"
    assert ch["public_key"].startswith("wc_")
    assert ch["allowed_origins"] == ["https://shop-a.vn", "http://localhost:5500"]
    assert ch["public_config"] == {
        "greeting": "Chào bạn đến Shop A!",
        "privacy_url": "https://shop-a.vn/privacy",
    }

    # Trang iframe /w/{public_key} áp dụng ngay CSP frame-ancestors mới.
    iframe = await client.get(f"/w/{ch['public_key']}")
    assert iframe.status_code == 200
    csp = iframe.headers["content-security-policy"]
    assert "frame-ancestors https://shop-a.vn http://localhost:5500" in csp

    # Cập nhật allowed_origins và greeting.
    patched = await client.patch(
        f"/api/v1/channels/{ch['id']}",
        json={"allowed_origins": ["https://new.shop-a.vn"], "greeting": "Xin chào!"},
        headers=CSRF,
    )
    assert patched.status_code == 200
    assert patched.json()["allowed_origins"] == ["https://new.shop-a.vn"]
    assert patched.json()["public_config"]["greeting"] == "Xin chào!"

    iframe2 = await client.get(f"/w/{ch['public_key']}")
    assert "frame-ancestors https://new.shop-a.vn" in iframe2.headers["content-security-policy"]


async def test_invalid_origin_or_privacy_url_rejected(app_client, session_factory):
    client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )

    bad_origin = await client.post(
        "/api/v1/channels/webchat",
        json={"allowed_origins": ["https://shop.vn/path"]},
        headers=CSRF,
    )
    assert bad_origin.status_code == 422

    bad_privacy = await client.post(
        "/api/v1/channels/webchat",
        json={"allowed_origins": ["https://shop.vn"], "privacy_url": "http://shop.vn/privacy"},
        headers=CSRF,
    )
    assert bad_privacy.status_code == 422
