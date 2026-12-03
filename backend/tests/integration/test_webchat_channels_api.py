"""Integration tests: tạo và cập nhật cấu hình Widget Webchat qua `/api/v1/channels` (PR 7)."""

from .conftest import TEST_SETTINGS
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
    assert ch["chat_url"] == f"{TEST_SETTINGS['public_origin']}/c/{ch['public_key']}"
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


async def test_wildcard_origin_opt_in_and_passive_embed_health(app_client, session_factory):
    client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )

    # Wildcard không bật opt-in => 422.
    rejected = await client.post(
        "/api/v1/channels/webchat",
        json={"allowed_origins": ["https://*.shop-w.vn"]},
        headers=CSRF,
    )
    assert rejected.status_code == 422

    # Bật allow_wildcard=True => 201 và chưa có tín hiệu nhúng.
    created = await client.post(
        "/api/v1/channels/webchat",
        json={"allowed_origins": ["https://*.shop-w.vn"], "allow_wildcard": True},
        headers=CSRF,
    )
    assert created.status_code == 201
    ch = created.json()
    assert ch["allowed_origins"] == ["https://*.shop-w.vn"]
    assert ch["allow_wildcard"] is True
    assert ch["last_seen_origin"] is None
    assert ch["last_seen_at"] is None

    # Site lạ nhúng iframe => KHÔNG ghi nhận last_seen_origin.
    foreign = await client.get(
        f"/w/{ch['public_key']}",
        headers={"Referer": "https://evil.vn/phish", "Sec-Fetch-Dest": "iframe"},
    )
    assert foreign.status_code == 200
    assert "frame-ancestors https://*.shop-w.vn" in foreign.headers["content-security-policy"]

    def find_ch(items: list[dict]) -> dict:
        return next(item for item in items if item["id"] == ch["id"])

    listed_after_foreign = find_ch((await client.get("/api/v1/channels")).json()["items"])
    assert listed_after_foreign["last_seen_origin"] is None

    # Subdomain một cấp hợp lệ nhúng iframe => ghi nhận thụ động origin sạch (không path/query).
    valid_load = await client.get(
        f"/w/{ch['public_key']}",
        headers={
            "Referer": "https://hn.shop-w.vn/san-pham/ao?utm=test",
            "Sec-Fetch-Dest": "iframe",
        },
    )
    assert valid_load.status_code == 200

    listed = find_ch((await client.get("/api/v1/channels")).json()["items"])
    assert listed["last_seen_origin"] == "https://hn.shop-w.vn"
    assert listed["last_seen_at"] is not None
    first_seen_at = listed["last_seen_at"]

    # Cập nhật greeting KHÔNG làm mất last_seen_origin / last_seen_at.
    patched = await client.patch(
        f"/api/v1/channels/{ch['id']}",
        json={"greeting": "Chào bạn!"},
        headers=CSRF,
    )
    assert patched.status_code == 200
    assert patched.json()["last_seen_origin"] == "https://hn.shop-w.vn"
    assert patched.json()["last_seen_at"] == first_seen_at

    # Tenant khác không nhìn thấy kênh hay tín hiệu sức khỏe của tenant này.
    other_client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", **o), session_factory, role="owner"
    )
    other_ids = {
        item["id"] for item in (await other_client.get("/api/v1/channels")).json()["items"]
    }
    assert ch["id"] not in other_ids
