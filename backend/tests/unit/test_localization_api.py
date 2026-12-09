"""Unit tests for Phase 6 localization validation and admin HTTP route registration."""

from __future__ import annotations

import pytest

from app.main import create_app
from app.shared.domain.localization import (
    available_locales_payload,
    validate_conversation_locale,
    validate_tenant_localization,
    validate_ui_locale,
)


def test_available_locales_payload_reflects_registry() -> None:
    payload = available_locales_payload()
    locale_codes = {item["code"] for item in payload["locales"]}
    currency_codes = {item["code"] for item in payload["currencies"]}
    assert {"vi", "en", "ja"}.issubset(locale_codes)
    assert {"VND", "USD", "JPY", "THB"}.issubset(currency_codes)
    assert all(item["autopilot_capable"] is True for item in payload["locales"])


def test_validate_tenant_localization_happy_path_and_invariants() -> None:
    res = validate_tenant_localization(
        default_locale="EN-us",
        supported_locales=["en", "vi-VN", "en"],
        autopilot_locales=["en"],
        currency="usd",
    )
    assert res.default_locale == "en"
    assert res.supported_locales == ("en", "vi")
    assert res.autopilot_locales == ("en",)
    assert res.currency == "USD"

    with pytest.raises(ValueError, match="must be included in supported_locales"):
        validate_tenant_localization(
            default_locale="ja",
            supported_locales=["vi", "en"],
            autopilot_locales=["vi"],
            currency="VND",
        )

    with pytest.raises(ValueError, match="must be in supported_locales"):
        validate_tenant_localization(
            default_locale="vi",
            supported_locales=["vi"],
            autopilot_locales=["vi", "en"],
            currency="VND",
        )

    with pytest.raises(ValueError, match="Unsupported currency"):
        validate_tenant_localization(
            default_locale="vi",
            supported_locales=["vi"],
            autopilot_locales=["vi"],
            currency="XYZ",
        )

    with pytest.raises(ValueError, match="unsupported locale"):
        validate_tenant_localization(
            default_locale="vi",
            supported_locales=["vi", "zz"],
            autopilot_locales=["vi"],
            currency="VND",
        )


def test_validate_ui_and_conversation_locales() -> None:
    assert validate_ui_locale("ja-JP") == "ja"
    with pytest.raises(ValueError, match="Unsupported ui_locale"):
        validate_ui_locale("fr")

    assert validate_conversation_locale(None) is None
    assert validate_conversation_locale("en-GB") == "en"
    with pytest.raises(ValueError, match="Unsupported conversation locale"):
        validate_conversation_locale("fr")


def test_localization_routes_registered_on_app() -> None:
    app = create_app()
    paths = app.openapi()["paths"]
    assert "get" in paths["/api/v1/locales"]
    assert "get" in paths["/api/v1/tenant/localization"]
    assert "patch" in paths["/api/v1/tenant/localization"]
    assert "patch" in paths["/api/v1/auth/me/preferences"]
    assert "patch" in paths["/api/v1/conversations/{conversation_id}/locale"]
