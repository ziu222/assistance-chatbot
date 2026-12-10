"""Unit tests cho Phase B3 — Chẩn đoán trạng thái AI từng hội thoại (Conversation Diagnostics)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.inbox.domain.diagnostics import (
    ConversationDiagnosticsInput,
    LatestRunSummary,
    evaluate_conversation_diagnostics,
)

NOW = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


def _inp(**overrides) -> ConversationDiagnosticsInput:
    base = {
        "conversation_status": "open",
        "handling": "bot",
        "provider": "webchat",
        "reply_window_expires_at": None,
        "now": NOW,
        "ai_enabled": True,
        "daily_cost_cap_micro": 5_000_000,
        "spent_today_micro": 100_000,
        "agent_mode": "shadow",
        "autopilot_intents": 0,
        "open_handoff_reason": None,
        "pending_order_count": 0,
        "latest_run": None,
    }
    base.update(overrides)
    return ConversationDiagnosticsInput(**base)


def test_paused_reasons_priority() -> None:
    assert evaluate_conversation_diagnostics(_inp(conversation_status="closed")).reason_code == (
        "conversation_closed"
    )
    assert evaluate_conversation_diagnostics(_inp(handling="human")).reason_code == "staff_handling"
    assert evaluate_conversation_diagnostics(_inp(handling="waiting_human")).reason_code == (
        "waiting_human_handoff"
    )
    assert evaluate_conversation_diagnostics(_inp(ai_enabled=False)).reason_code == (
        "tenant_ai_disabled"
    )
    assert (
        evaluate_conversation_diagnostics(
            _inp(daily_cost_cap_micro=1_000_000, spent_today_micro=1_000_000)
        ).reason_code
        == "daily_budget_exhausted"
    )
    assert evaluate_conversation_diagnostics(_inp(agent_mode=None)).reason_code == (
        "no_agent_on_channel"
    )
    assert evaluate_conversation_diagnostics(_inp(agent_mode="manual")).reason_code == (
        "agent_mode_manual"
    )


def test_active_automation_modes() -> None:
    shadow = evaluate_conversation_diagnostics(_inp(agent_mode="shadow"))
    assert shadow.automation_active is True
    assert shadow.status_code == "active_shadow"
    assert shadow.reason_code == "shadow_draft_only"

    learning = evaluate_conversation_diagnostics(_inp(agent_mode="learning"))
    assert learning.automation_active is True
    assert learning.status_code == "active_learning"
    assert learning.reason_code == "learning_assisted"

    auto = evaluate_conversation_diagnostics(_inp(agent_mode="learning", autopilot_intents=2))
    assert auto.automation_active is True
    assert auto.status_code == "active_autopilot"
    assert auto.reason_code == "autopilot_enabled"


def test_reply_window_states_and_latest_run() -> None:
    run = LatestRunSummary(id=uuid4(), status="drafted", intent="price_quote", started_at=NOW)

    open_win = evaluate_conversation_diagnostics(
        _inp(
            provider="messenger",
            reply_window_expires_at=NOW + timedelta(hours=10),
            latest_run=run,
        )
    )
    assert open_win.reply_window_status == "open"
    assert open_win.latest_run == run

    soon = evaluate_conversation_diagnostics(
        _inp(provider="messenger", reply_window_expires_at=NOW + timedelta(minutes=45))
    )
    assert soon.reply_window_status == "expiring_soon"

    expired = evaluate_conversation_diagnostics(
        _inp(provider="messenger", reply_window_expires_at=NOW - timedelta(minutes=1))
    )
    assert expired.reply_window_status == "expired"
    assert expired.automation_active is False
    assert expired.reason_code == "reply_window_expired"
