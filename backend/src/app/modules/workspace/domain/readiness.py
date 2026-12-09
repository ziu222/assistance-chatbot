"""Động cơ kiểm tra độ sẵn sàng & chẩn đoán trạng thái vận hành cửa hàng (hàm thuần)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.shared.domain.budget import MicroUsdBudget

OperationalState = Literal[
    "draft_setup",
    "sandbox_shadow",
    "supervised_hybrid",
    "autopilot_active",
    "emergency_paused",
]

BlockerCode = Literal[
    "no_active_channel",
    "knowledge_empty",
    "no_agent_configured",
    "tenant_kill_switch_off",
    "daily_budget_exhausted",
    "agent_mode_manual",
    "agent_mode_shadow",
]

TargetView = Literal["channels", "knowledge", "policy", "agent", "shadow", "inbox"]


@dataclass(frozen=True)
class WorkspaceSnapshot:
    """Ảnh chụp số liệu vận hành của một tenant từ DB (đầu vào thuần cho hàm đánh giá)."""

    active_channels: int
    knowledge_items: int
    has_policy_release: bool
    policy_auto_send: bool
    total_agents: int
    shadow_agents: int
    learning_agents: int
    autopilot_intents: int
    ai_enabled: bool
    daily_cost_cap_micro: int
    spent_today_micro: int
    open_conversations: int = 0
    waiting_handoffs: int = 0
    pending_orders: int = 0


@dataclass(frozen=True)
class ReadinessBlocker:
    code: BlockerCode
    target_view: TargetView
    can_quick_fix: bool


@dataclass(frozen=True)
class ChecklistItem:
    id: Literal["channel", "knowledge", "policy", "agent", "budget"]
    done: bool
    target_view: TargetView
    current_value: int
    target_value: int


@dataclass(frozen=True)
class WorkspaceReadiness:
    operational_state: OperationalState
    active_blocker: ReadinessBlocker | None
    checklist: tuple[ChecklistItem, ...]
    completed_steps: int
    total_steps: int
    budget: MicroUsdBudget
    open_conversations: int
    waiting_handoffs: int
    pending_orders: int
    can_run_quick_setup: bool


MIN_RECOMMENDED_KNOWLEDGE = 3


def evaluate_workspace_readiness(snap: WorkspaceSnapshot) -> WorkspaceReadiness:
    """Xác định trạng thái vận hành chuẩn ERP & 1 lý do gốc (nếu AI chưa sẵn sàng trả lời)."""
    budget = MicroUsdBudget(
        cap_micro=max(0, snap.daily_cost_cap_micro),
        spent_micro=max(0, snap.spent_today_micro),
    )

    has_channel = snap.active_channels > 0
    has_knowledge = snap.knowledge_items >= MIN_RECOMMENDED_KNOWLEDGE
    has_active_agent = (snap.shadow_agents + snap.learning_agents) > 0
    budget_ok = not budget.is_exhausted

    checklist = (
        ChecklistItem(
            id="channel",
            done=has_channel,
            target_view="channels",
            current_value=snap.active_channels,
            target_value=1,
        ),
        ChecklistItem(
            id="knowledge",
            done=has_knowledge,
            target_view="knowledge",
            current_value=snap.knowledge_items,
            target_value=MIN_RECOMMENDED_KNOWLEDGE,
        ),
        ChecklistItem(
            id="policy",
            done=snap.has_policy_release,
            target_view="policy",
            current_value=1 if snap.has_policy_release else 0,
            target_value=1,
        ),
        ChecklistItem(
            id="agent",
            done=snap.total_agents > 0 and has_active_agent and snap.ai_enabled,
            target_view="agent",
            current_value=snap.shadow_agents + snap.learning_agents,
            target_value=1,
        ),
        ChecklistItem(
            id="budget",
            done=budget_ok,
            target_view="agent",
            current_value=0 if budget.is_exhausted else 1,
            target_value=1,
        ),
    )
    completed = sum(1 for item in checklist if item.done)

    # 1. Xác định 1 lý do gốc (Root Cause Blocker) theo thứ tự ưu tiên vận hành.
    blocker: ReadinessBlocker | None = None
    if not has_channel:
        blocker = ReadinessBlocker("no_active_channel", "channels", can_quick_fix=False)
    elif snap.total_agents == 0:
        blocker = ReadinessBlocker("no_agent_configured", "agent", can_quick_fix=True)
    elif not snap.ai_enabled:
        blocker = ReadinessBlocker("tenant_kill_switch_off", "agent", can_quick_fix=True)
    elif budget.is_exhausted:
        blocker = ReadinessBlocker("daily_budget_exhausted", "agent", can_quick_fix=False)
    elif not has_active_agent:
        blocker = ReadinessBlocker("agent_mode_manual", "agent", can_quick_fix=True)
    elif snap.knowledge_items == 0:
        blocker = ReadinessBlocker("knowledge_empty", "knowledge", can_quick_fix=False)
    elif snap.autopilot_intents == 0 and snap.shadow_agents > 0 and snap.learning_agents == 0:
        blocker = ReadinessBlocker("agent_mode_shadow", "shadow", can_quick_fix=False)

    # 2. Xác định trạng thái vận hành chuẩn ERP (5 trạng thái).
    if not has_channel or snap.total_agents == 0:
        state: OperationalState = "draft_setup"
    elif not snap.ai_enabled or budget.is_exhausted:
        state = "emergency_paused"
    elif snap.autopilot_intents > 0:
        state = "autopilot_active"
    elif snap.learning_agents > 0:
        state = "supervised_hybrid"
    elif snap.shadow_agents > 0:
        state = "sandbox_shadow"
    else:
        state = "draft_setup"

    can_quick_setup = has_channel and (
        snap.total_agents == 0
        or not snap.has_policy_release
        or not snap.ai_enabled
        or not has_active_agent
    )

    return WorkspaceReadiness(
        operational_state=state,
        active_blocker=blocker,
        checklist=checklist,
        completed_steps=completed,
        total_steps=len(checklist),
        budget=budget,
        open_conversations=snap.open_conversations,
        waiting_handoffs=snap.waiting_handoffs,
        pending_orders=snap.pending_orders,
        can_run_quick_setup=can_quick_setup,
    )
