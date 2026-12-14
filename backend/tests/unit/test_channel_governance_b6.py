"""Unit tests cho Phase B6 — AI Trust Center, ChannelAutopilotCap, link/dedup & Diagnostics."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.inbox.domain.diagnostics import (
    ConversationDiagnosticsInput,
    evaluate_conversation_diagnostics,
)
from app.modules.outbound.domain.channels import (
    check_channel_send,
    has_disallowed_external_link,
    is_duplicate_reply_in_window,
)
from app.modules.outbound.domain.gate import (
    AiGateInput,
    channel_autopilot_cap,
    send_decision,
)
from app.shared.domain.rbac import Capability, Role, has_capability

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
_CFG = {"template_key": "faq_sales_quote", "template_version": 5, "prompt_version": "v1"}


def _passing(**overrides) -> AiGateInput:
    base = AiGateInput(
        ai_enabled=True,
        auto_send=True,
        intents=("faq",),
        enabled_intents=frozenset({"faq"}),
        handoff_intents=frozenset({"complaint"}),
        run_config_key=_CFG,
        enabled_config_keys={"faq": _CFG},
        served_model_ok=True,
        grounded=True,
        validation_problems=(),
        needs_human=False,
        order_active=False,
        product_mismatch=False,
        handling="bot",
        conversation_status="open",
        based_on_sequence=5,
        latest_customer_sequence=5,
        human_replied_after=False,
        bot_streak=0,
        max_bot_streak=3,
        provider="webchat",
        channel_allowed=True,
        catalog_stale=False,
    )
    return replace(base, **overrides)


def test_channel_autopilot_cap_defaults_and_opt_in() -> None:
    web = channel_autopilot_cap("webchat")
    assert web.max_mode == "autopilot" and not web.requires_explicit_opt_in

    for mkt in ("shopee", "tiktok", "pancake_shopee", "pancake_tiktok"):
        capped = channel_autopilot_cap(mkt)
        assert capped.max_mode == "learning"
        assert capped.requires_explicit_opt_in is True

        opt_in_only = channel_autopilot_cap(
            mkt, allow_marketplace_autopilot=True, marketplace_adapter_ready=False
        )
        assert opt_in_only.max_mode == "learning"

        unlocked = channel_autopilot_cap(
            mkt, allow_marketplace_autopilot=True, marketplace_adapter_ready=True
        )
        assert unlocked.max_mode == "autopilot"


def test_send_decision_marketplace_cap_and_unlock() -> None:
    assert send_decision(_passing(provider="shopee")) == "channel_capped_to_learning"
    assert (
        send_decision(
            _passing(
                provider="shopee",
                allow_marketplace_autopilot=True,
                marketplace_adapter_ready=False,
            )
        )
        == "channel_capped_to_learning"
    )
    assert (
        send_decision(
            _passing(
                provider="shopee",
                allow_marketplace_autopilot=True,
                marketplace_adapter_ready=True,
            )
        )
        is None
    )


def test_marketplace_external_link_allowlist() -> None:
    # Link Shopee nội sàn hợp lệ
    ok_res = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        text="Xem sản phẩm tại https://shopee.vn/ao-khoac-gio-i.123 ạ",
        check_delivery_ready=False,
    )
    assert ok_res.allowed is True

    # Link domain ngoài sàn hoặc Zalo/FB off-platform bị chặn
    bad_ext = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        text="Đặt trên web ngoài https://myshop.vn/sale nhé ạ",
        check_delivery_ready=False,
    )
    assert not bad_ext.allowed and bad_ext.reason == "disallowed_external_link"

    bad_zalo = check_channel_send(
        "tiktok",
        last_customer_at=NOW,
        now=NOW,
        text="Nhắn qua zalo.me/0909123456 để giảm giá nhé",
        check_delivery_ready=False,
    )
    assert not bad_zalo.allowed and bad_zalo.reason == "disallowed_external_link"
    assert (
        has_disallowed_external_link("https://shop.tiktok.com/view/product/1", ("tiktok.com",))
        is False
    )


def test_shopee_24h_duplicate_reply_prevention() -> None:
    recent = [("Áo khoác giá 250.000đ, còn đủ size S M ạ.", NOW - timedelta(hours=3))]
    # Trùng nguyên văn (khác hoa thường / khoảng trắng) trong 24h -> chặn
    dup = check_channel_send(
        "shopee",
        last_customer_at=NOW,
        now=NOW,
        text="áo  khoác   giá 250.000đ, còn đủ size s m ạ.",
        recent_replies=recent,
        check_delivery_ready=False,
    )
    assert not dup.allowed and dup.reason == "duplicate_reply_24h"

    # Quá 24h thì được phép gửi lại
    old = [("Áo khoác giá 250.000đ", NOW - timedelta(hours=25))]
    assert (
        is_duplicate_reply_in_window(
            "Áo khoác giá 250.000đ", old, now=NOW, window=timedelta(hours=24)
        )
        is False
    )


def test_diagnostics_marketplace_reasons_and_bottlenecks() -> None:
    base = ConversationDiagnosticsInput(
        conversation_status="open",
        handling="bot",
        provider="shopee",
        reply_window_expires_at=None,
        now=NOW,
        ai_enabled=True,
        daily_cost_cap_micro=2_000_000,
        spent_today_micro=500_000,
        agent_mode="learning",
        autopilot_intents=0,
    )

    capped = evaluate_conversation_diagnostics(base)
    assert capped.reason_code == "channel_capped_to_learning"
    assert capped.bottleneck == "channel_policy"
    assert capped.channel_max_mode == "learning"

    auth_exp = evaluate_conversation_diagnostics(replace(base, provider_auth_expired=True))
    assert auth_exp.reason_code == "provider_auth_expired"
    assert auth_exp.bottleneck == "channel_policy"

    link_block = evaluate_conversation_diagnostics(replace(base, latest_draft_link_restricted=True))
    assert link_block.reason_code == "marketplace_link_restricted"
    assert link_block.bottleneck == "channel_policy"

    dup_block = evaluate_conversation_diagnostics(replace(base, latest_draft_duplicate_24h=True))
    assert dup_block.reason_code == "duplicate_reply_24h"
    assert dup_block.bottleneck == "channel_policy"

    budget_block = evaluate_conversation_diagnostics(
        replace(base, provider="webchat", spent_today_micro=2_000_000)
    )
    assert budget_block.reason_code == "daily_budget_exhausted"
    assert budget_block.bottleneck == "budget"


def test_only_owner_can_opt_in_marketplace_autopilot() -> None:
    assert has_capability(Role.OWNER, Capability.AUTOPILOT_PROMOTE) is True
    assert has_capability(Role.ADMIN, Capability.AUTOPILOT_PROMOTE) is False
    assert has_capability(Role.STAFF, Capability.AUTOPILOT_PROMOTE) is False
    # Placeholder unused uuid import guard
    assert uuid4().version == 4
