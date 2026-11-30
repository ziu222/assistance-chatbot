"""Integration tests: quản lý kết nối Zalo OA qua `/api/v1/channels` (PR 10)."""

from cryptography.fernet import Fernet

from app.modules.integration.infrastructure.zalo import connections as zalo_connections

from .test_staff_api import CSRF, logged_in

TEST_CRED_KEY = Fernet.generate_key().decode("ascii")


async def test_create_list_and_rotate_zalo_channel(app_client, session_factory):
    client, ctx, *_ = await logged_in(
        lambda **o: app_client("https://api.test", channel_credentials_key=TEST_CRED_KEY, **o),
        session_factory,
        role="owner",
    )

    created = await client.post(
        "/api/v1/channels/zalo",
        json={
            "oa_id": "3829104756001",
            "app_id": "9988776655",
            "oa_secret_key": "zalo-secret-key-initial",
            "access_token": "zalo-access-token-initial",
            "refresh_token": "zalo-refresh-token-initial",
        },
        headers=CSRF,
    )
    assert created.status_code == 201
    ch = created.json()
    assert ch["provider"] == "zalo_oa"
    assert ch["external_account_id"] == "3829104756001"
    assert ch["has_credentials"] is True
    assert ch["webhook_url"] == "http://widget.test/webhooks/zalo"
    # Tuyệt đối không lộ plaintext secret trong response
    assert "zalo-secret-key-initial" not in created.text
    assert "zalo-access-token-initial" not in created.text

    # Trùng oa_id đang active -> 409
    dup = await client.post(
        "/api/v1/channels/zalo",
        json={
            "oa_id": "3829104756001",
            "app_id": "9988776655",
            "oa_secret_key": "zalo-secret-key-2",
            "access_token": "zalo-access-token-2",
            "refresh_token": "zalo-refresh-token-2",
        },
        headers=CSRF,
    )
    assert dup.status_code == 409

    # Xoay vòng riêng access_token (giữ nguyên các trường khác)
    patched = await client.patch(
        f"/api/v1/channels/{ch['id']}",
        json={"access_token": "zalo-access-token-rotated"},
        headers=CSRF,
    )
    assert patched.status_code == 200
    assert "zalo-access-token-rotated" not in patched.text

    # Gửi nhầm trường Messenger vào kết nối Zalo -> 422
    wrong_provider = await client.patch(
        f"/api/v1/channels/{ch['id']}",
        json={"page_access_token": "messenger-token-wrong"},
        headers=CSRF,
    )
    assert wrong_provider.status_code == 422

    async with session_factory() as s:
        conn = await zalo_connections.by_oa_id(s, "3829104756001", TEST_CRED_KEY)
    assert conn is not None
    assert conn.tenant_id == ctx.tenant_id
    assert conn.access_token == "zalo-access-token-rotated"
    assert conn.refresh_token == "zalo-refresh-token-initial"
    assert conn.oa_secret_key == "zalo-secret-key-initial"


async def test_agent_cannot_create_zalo_channel(app_client, session_factory):
    client, *_ = await logged_in(
        lambda **o: app_client("https://api.test", channel_credentials_key=TEST_CRED_KEY, **o),
        session_factory,
        role="agent",
    )
    resp = await client.post(
        "/api/v1/channels/zalo",
        json={
            "oa_id": "3829104756002",
            "app_id": "9988776655",
            "oa_secret_key": "zalo-secret-key-initial",
            "access_token": "zalo-access-token-initial",
            "refresh_token": "zalo-refresh-token-initial",
        },
        headers=CSRF,
    )
    assert resp.status_code == 403
