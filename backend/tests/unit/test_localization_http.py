"""Unit tests for Step 6 HTTP endpoints (localization, preferences, locale override, webchat)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config.settings import Settings
from app.main import create_app
from app.modules.identity.domain.authorization import StaffActor
from app.modules.identity.presentation.http.auth import current_staff
from app.modules.integration.infrastructure.webchat.connections import WebchatConnection
from app.modules.integration.infrastructure.webchat.token import TokenSigner

STAFF_ORIGIN = "http://localhost:5173"
PUBLIC_ORIGIN = "http://localhost:8000"
CSRF_HEADERS = {"origin": STAFF_ORIGIN, "x-requested-with": "XMLHttpRequest"}


class _FakeTx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


class _FakeSession:
    def __init__(self, *, role: str = "owner") -> None:
        self.tenant_id = uuid4()
        self.user_id = uuid4()
        self.conv_id = uuid4()
        self.role = role
        self.tenant_loc = SimpleNamespace(
            default_locale="vi",
            supported_locales=["vi", "en"],
            autopilot_locales=["vi"],
            currency="VND",
        )
        self.user_ui_locale = "vi"
        self.conv_locale: str | None = None
        self.conv_locale_source = "default"
        self.conn = WebchatConnection(
            id=uuid4(),
            tenant_id=self.tenant_id,
            allowed_origins=[PUBLIC_ORIGIN],
            public_config={
                "greeting": {"vi": "Chào bạn!", "en": "Hello!"},
                "theme": {"color": "#0b6e4f"},
            },
            default_locale="vi",
            supported_locales=("vi", "en"),
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    def begin(self):
        return _FakeTx()


def _build_test_client(session: _FakeSession) -> TestClient:
    settings = Settings(
        staff_origin=STAFF_ORIGIN,
        public_origin=PUBLIC_ORIGIN,
        webchat_token_secrets={"k1": "0123456789abcdef0123456789abcdef"},
        webchat_token_kid="k1",
    )
    app = create_app(settings)
    app.state.settings = settings
    app.state.session_factory = lambda: session
    app.state.rate_limiter = None
    app.state.token_signer = TokenSigner(
        settings.webchat_token_secrets, active_kid="k1", ttl_seconds=3600
    )

    actor = StaffActor(
        user_id=session.user_id,
        tenant_id=session.tenant_id,
        role=session.role,
        email="staff@shop.test",
        display_name="Staff",
        tenant_name="Shop",
        tenant_slug="shop",
        ui_locale=session.user_ui_locale,
    )
    app.dependency_overrides[current_staff] = lambda: actor
    return TestClient(app)


def test_localization_and_preferences_http_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.modules.identity.infrastructure import localization as loc_repo
    from app.shared.domain.localization import TenantLocalization

    session = _FakeSession(role="owner")

    async def _get(_s, _tid):
        return TenantLocalization(
            default_locale=session.tenant_loc.default_locale,
            supported_locales=tuple(session.tenant_loc.supported_locales),
            autopilot_locales=tuple(session.tenant_loc.autopilot_locales),
            currency=session.tenant_loc.currency,
        )

    async def _save(_s, _tid, cfg: TenantLocalization):
        session.tenant_loc = SimpleNamespace(
            default_locale=cfg.default_locale,
            supported_locales=list(cfg.supported_locales),
            autopilot_locales=list(cfg.autopilot_locales),
            currency=cfg.currency,
        )

    async def _save_ui(_s, _uid, ui_locale: str):
        session.user_ui_locale = ui_locale

    monkeypatch.setattr(loc_repo, "get_tenant_localization", _get)
    monkeypatch.setattr(loc_repo, "lock_tenant_localization", _get)
    monkeypatch.setattr(loc_repo, "save_tenant_localization", _save)
    monkeypatch.setattr(loc_repo, "update_user_ui_locale", _save_ui)

    client = _build_test_client(session)

    r_list = client.get("/api/v1/locales")
    assert r_list.status_code == 200
    assert {x["code"] for x in r_list.json()["locales"]} >= {"vi", "en", "ja"}

    r_get = client.get("/api/v1/tenant/localization")
    assert r_get.status_code == 200
    assert r_get.json()["currency"] == "VND"

    r_patch = client.patch(
        "/api/v1/tenant/localization",
        headers=CSRF_HEADERS,
        json={
            "default_locale": "en",
            "supported_locales": ["vi", "en"],
            "autopilot_locales": ["vi", "en"],
            "currency": "USD",
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json() == {
        "default_locale": "en",
        "supported_locales": ["vi", "en"],
        "autopilot_locales": ["vi", "en"],
        "currency": "USD",
    }

    r_pref = client.patch(
        "/api/v1/auth/me/preferences",
        headers=CSRF_HEADERS,
        json={"ui_locale": "ja-JP"},
    )
    assert r_pref.status_code == 200
    assert r_pref.json() == {"ui_locale": "ja"}

    # Non-owner admin cannot modify autopilot_locales.
    admin_client = _build_test_client(_FakeSession(role="admin"))
    r_forbidden = admin_client.patch(
        "/api/v1/tenant/localization",
        headers=CSRF_HEADERS,
        json={"autopilot_locales": ["vi", "en"]},
    )
    assert r_forbidden.status_code == 403


def test_conversation_locale_override_and_public_webchat_locale_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.inbox.infrastructure import lifecycle, queries
    from app.modules.integration.infrastructure.webchat import connections
    from app.modules.integration.presentation.http import public_webchat

    session = _FakeSession(role="agent")

    async def _set_locale(_s, _ctx, cid, *, locale: str | None):
        if cid != session.conv_id:
            return False
        session.conv_locale = locale
        session.conv_locale_source = "staff_override" if locale else "default"
        return True

    async def _get_conv(_s, _ctx, cid):
        now = datetime.now(UTC)
        return SimpleNamespace(
            id=cid,
            status="open",
            last_sequence=1,
            last_message_at=now,
            last_message_preview="Hello",
            unread_count=0,
            version=1,
            handling="bot",
            locale=session.conv_locale,
            locale_source=session.conv_locale_source,
            created_at=now - timedelta(minutes=5),
            closed_at=None,
            customer_id=uuid4(),
            customer_name="Alice",
            connection_id=session.conn.id,
            provider="webchat",
            last_customer_at=now,
        )

    async def _no_rate_limit(*_args, **_kwargs):
        return None

    async def _by_public_key(_s, key: str):
        return session.conn if key == "wpk_test" else None

    monkeypatch.setattr(lifecycle, "set_conversation_locale", _set_locale)
    monkeypatch.setattr(queries, "get_conversation", _get_conv)
    monkeypatch.setattr(public_webchat, "enforce_rate_limit", _no_rate_limit)
    monkeypatch.setattr(connections, "by_public_key", _by_public_key)

    client = _build_test_client(session)

    r_conv = client.patch(
        f"/api/v1/conversations/{session.conv_id}/locale",
        headers=CSRF_HEADERS,
        json={"locale": "en-US"},
    )
    assert r_conv.status_code == 200
    assert r_conv.json()["locale"] == "en"
    assert r_conv.json()["locale_source"] == "staff_override"

    r_sess_en = client.post(
        "/public/webchat/v1/sessions",
        headers={"origin": PUBLIC_ORIGIN},
        json={"public_key": "wpk_test", "locale_hint": "en-US"},
    )
    assert r_sess_en.status_code == 200
    assert r_sess_en.json()["locale"] == "en"
    assert r_sess_en.json()["config"]["greeting"] == "Hello!"

    # Unsupported hint ("ja" not in tenant's ["vi", "en"]) falls back to default_locale "vi".
    r_sess_fallback = client.post(
        "/public/webchat/v1/sessions",
        headers={"origin": PUBLIC_ORIGIN},
        json={"public_key": "wpk_test", "locale_hint": "ja"},
    )
    assert r_sess_fallback.status_code == 200
    assert r_sess_fallback.json()["locale"] == "vi"
    assert r_sess_fallback.json()["config"]["greeting"] == "Chào bạn!"
