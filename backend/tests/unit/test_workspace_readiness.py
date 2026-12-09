"""Unit tests cho Phase B2 — Workspace Readiness Engine & BotSilenceReasonResolver."""

from __future__ import annotations

from app.modules.workspace.domain.readiness import (
    WorkspaceSnapshot,
    evaluate_workspace_readiness,
)


def _snap(**overrides) -> WorkspaceSnapshot:
    base = {
        "active_channels": 1,
        "knowledge_items": 5,
        "has_policy_release": True,
        "policy_auto_send": True,
        "total_agents": 1,
        "shadow_agents": 1,
        "learning_agents": 0,
        "autopilot_intents": 0,
        "ai_enabled": True,
        "daily_cost_cap_micro": 5_000_000,
        "spent_today_micro": 100_000,
        "open_conversations": 2,
        "waiting_handoffs": 1,
        "pending_orders": 1,
    }
    base.update(overrides)
    return WorkspaceSnapshot(**base)


def test_draft_setup_when_no_channel() -> None:
    r = evaluate_workspace_readiness(_snap(active_channels=0, total_agents=0))
    assert r.operational_state == "draft_setup"
    assert r.active_blocker is not None
    assert r.active_blocker.code == "no_active_channel"
    assert r.active_blocker.target_view == "channels"
    assert not r.can_run_quick_setup


def test_draft_setup_when_no_agent_can_quick_setup() -> None:
    r = evaluate_workspace_readiness(_snap(total_agents=0, shadow_agents=0, ai_enabled=False))
    assert r.operational_state == "draft_setup"
    assert r.active_blocker is not None
    assert r.active_blocker.code == "no_agent_configured"
    assert r.active_blocker.can_quick_fix is True
    assert r.can_run_quick_setup is True


def test_emergency_paused_when_kill_switch_off() -> None:
    r = evaluate_workspace_readiness(_snap(ai_enabled=False))
    assert r.operational_state == "emergency_paused"
    assert r.active_blocker is not None
    assert r.active_blocker.code == "tenant_kill_switch_off"
    assert r.active_blocker.can_quick_fix is True


def test_emergency_paused_when_daily_budget_exhausted() -> None:
    r = evaluate_workspace_readiness(
        _snap(daily_cost_cap_micro=5_000_000, spent_today_micro=5_000_000)
    )
    assert r.operational_state == "emergency_paused"
    assert r.active_blocker is not None
    assert r.active_blocker.code == "daily_budget_exhausted"
    assert r.budget.is_exhausted is True


def test_sandbox_shadow_state() -> None:
    r = evaluate_workspace_readiness(_snap(shadow_agents=1, learning_agents=0, autopilot_intents=0))
    assert r.operational_state == "sandbox_shadow"
    assert r.active_blocker is not None
    assert r.active_blocker.code == "agent_mode_shadow"
    assert r.completed_steps == 5
    assert r.total_steps == 5
    assert r.can_run_quick_setup is False


def test_supervised_hybrid_and_autopilot_active() -> None:
    hybrid = evaluate_workspace_readiness(_snap(shadow_agents=0, learning_agents=1))
    assert hybrid.operational_state == "supervised_hybrid"
    assert hybrid.active_blocker is None

    auto = evaluate_workspace_readiness(
        _snap(shadow_agents=0, learning_agents=1, autopilot_intents=2)
    )
    assert auto.operational_state == "autopilot_active"
    assert auto.active_blocker is None
