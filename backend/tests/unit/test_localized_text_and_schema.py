"""Unit tests for LocalizedText, PolicyConfig/OrderFlowConfig i18n, and migration 0034."""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.modules.conversation.infrastructure.persistence.models import ConversationModel
from app.modules.conversation_policy.domain.policy import (
    HandoffAckConfig,
    PolicyConfig,
    PolicyState,
    WelcomeConfig,
    decide,
    render_handoff_ack,
)
from app.modules.orders.domain.order_flow import OrderFlowConfig, render_block
from app.shared.domain.localized_text import resolve_localized_text, validate_localized_text

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations" / "versions"


def test_resolve_localized_text_fallback_order() -> None:
    assert resolve_localized_text(None, locale="en") is None
    assert resolve_localized_text("Xin chào", locale="en") == "Xin chào"

    mapping = {
        "vi": "Xin chào {shop_name}",
        "en": "Hello from {shop_name}",
        "default": "Welcome to {shop_name}",
    }
    assert resolve_localized_text(mapping, locale="en") == "Hello from {shop_name}"
    assert resolve_localized_text(mapping, locale="en-US") == "Hello from {shop_name}"
    assert (
        resolve_localized_text(mapping, locale="ja", default_locale="vi") == "Xin chào {shop_name}"
    )
    assert (
        resolve_localized_text({"default": "Fallback", "ja": "こんにちは"}, locale="ko")
        == "Fallback"
    )
    assert resolve_localized_text({"ja": "こんにちは"}, locale="ko", default_locale="fr") == (
        "こんにちは"
    )
    assert resolve_localized_text({"en": "   ", "vi": "Chào bạn"}, locale="en") == "Chào bạn"


def test_validate_localized_text_rejects_bad_keys_and_lengths() -> None:
    assert validate_localized_text({"EN": "Hello", "vi-VN": "Chào"}, max_length=50) == {
        "en": "Hello",
        "vi-vn": "Chào",
    }
    with pytest.raises(ValueError, match="invalid locale key"):
        validate_localized_text({"bad key!": "Hello"}, max_length=50)
    with pytest.raises(ValueError, match="duplicate locale key"):
        validate_localized_text({"en": "Hi", "EN": "Hello"}, max_length=50)
    with pytest.raises(ValueError, match="exceeds max length"):
        validate_localized_text({"en": "x" * 11}, max_length=10)
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_localized_text({}, max_length=50, require_non_empty=True)


def test_policy_config_localized_text_validation_and_rendering() -> None:
    cfg = PolicyConfig(
        welcome=WelcomeConfig(
            enabled=True,
            text={
                "vi": "Dạ {shop_name} chào bạn ạ!",
                "en": "Welcome to {shop_name}!",
            },
        ),
        handoff_ack=HandoffAckConfig(
            enabled=True,
            text={
                "vi": "{shop_name} đã chuyển tới nhân viên.",
                "en": "{shop_name} has connected you to an agent.",
            },
        ),
    )
    now = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
    state = PolicyState(
        handling="bot",
        is_new_conversation=True,
        prev_message_at=None,
        last_sent={},
    )

    en_dec = decide(cfg, state, now, shop_name="Atlas", locale="en", default_locale="vi")
    assert en_dec.situation == "welcome"
    assert en_dec.text == "Welcome to Atlas!"

    ja_dec = decide(cfg, state, now, shop_name="Atlas", locale="ja", default_locale="vi")
    assert ja_dec.text == "Dạ Atlas chào bạn ạ!"

    assert (
        render_handoff_ack(cfg, now, shop_name="Atlas", locale="en", default_locale="vi")
        == "Atlas has connected you to an agent."
    )

    with pytest.raises(ValidationError, match="unknown variables"):
        WelcomeConfig(enabled=True, text={"en": "Hi {unknown_var}"})

    with pytest.raises(ValidationError, match="enabled situation needs a text"):
        WelcomeConfig(enabled=True, text={"en": "   "})


def test_order_flow_config_localized_text_and_render_block() -> None:
    cfg = OrderFlowConfig(
        confirm_text={
            "vi": "Em đã ghi nhận đơn ạ.",
            "en": "We have noted your order request; our staff will confirm shortly.",
        },
        payment_text={
            "vi": "Hỗ trợ COD và chuyển khoản.",
            "en": "We accept COD and bank transfer.",
        },
    )
    items = [{"sku": "SKU-1", "variant": "M", "quantity": 1}]
    customer = {"name": "Alice", "phone": "+14155550199", "address": "123 Main St"}

    en_block = render_block(cfg, "webchat", items, customer, [], locale="en", default_locale="vi")
    assert "We have noted your order request; our staff will confirm shortly." in en_block
    assert "We accept COD and bank transfer." in en_block

    ja_block = render_block(cfg, "webchat", items, customer, [], locale="ja", default_locale="vi")
    assert "Em đã ghi nhận đơn ạ." in ja_block
    assert "Hỗ trợ COD và chuyển khoản." in ja_block

    with pytest.raises(ValidationError, match="cannot be empty"):
        OrderFlowConfig(confirm_text={"en": "  "})


def test_migration_0034_and_conversation_model_columns() -> None:
    mig_path = MIGRATIONS_DIR / "20261208_0034_multilingual_and_currency.py"
    spec = importlib.util.spec_from_file_location("mig_0034", mig_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert mod.revision == "0034"
    assert mod.down_revision == "0033"
    up_sql = "\n".join(mod.UP)
    down_sql = "\n".join(mod.DOWN)
    for table in (
        "tenants",
        "users",
        "conversations",
        "faq_entries",
        "knowledge_docs",
        "eval_cases",
    ):
        assert table in up_sql
        assert table in down_sql
    assert "ck_tenant_default_in_supported" in up_sql
    assert "ck_tenant_autopilot_in_supported" in up_sql
    assert "ck_conversations_locale_source" in up_sql

    cols = set(ConversationModel.__table__.columns.keys())
    assert {"locale", "locale_source", "locale_updated_at"}.issubset(cols)
