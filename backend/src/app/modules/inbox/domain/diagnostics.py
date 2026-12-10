"""Chẩn đoán trạng thái tự động hóa AI & khung phản hồi cho từng hội thoại (hàm thuần)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from app.shared.domain.budget import MicroUsdBudget

AutomationStatusCode = Literal[
    "active_autopilot",
    "active_learning",
    "active_shadow",
    "paused",
]

ConversationReasonCode = Literal[
    "conversation_closed",
    "staff_handling",
    "waiting_human_handoff",
    "tenant_ai_disabled",
    "daily_budget_exhausted",
    "no_agent_on_channel",
    "agent_mode_manual",
    "reply_window_expired",
    "shadow_draft_only",
    "learning_assisted",
    "autopilot_enabled",
]

ReplyWindowStatus = Literal["unlimited", "open", "expiring_soon", "expired"]

EXPIRING_SOON_THRESHOLD = timedelta(hours=2)


@dataclass(frozen=True)
class LatestRunSummary:
    id: UUID
    status: str
    intent: str | None
    started_at: datetime | None


@dataclass(frozen=True)
class ConversationDiagnosticsInput:
    conversation_status: str
    handling: str
    provider: str
    reply_window_expires_at: datetime | None
    now: datetime
    ai_enabled: bool
    daily_cost_cap_micro: int
    spent_today_micro: int
    agent_mode: str | None
    autopilot_intents: int
    open_handoff_reason: str | None = None
    pending_order_count: int = 0
    latest_run: LatestRunSummary | None = None


@dataclass(frozen=True)
class ConversationDiagnostics:
    automation_active: bool
    status_code: AutomationStatusCode
    reason_code: ConversationReasonCode
    reply_window_status: ReplyWindowStatus
    reply_window_expires_at: datetime | None
    open_handoff_reason: str | None
    pending_order_count: int
    latest_run: LatestRunSummary | None


def _evaluate_reply_window(
    provider: str,
    expires_at: datetime | None,
    now: datetime,
) -> ReplyWindowStatus:
    if provider == "webchat" or expires_at is None:
        return "unlimited"
    remaining = expires_at - now
    if remaining <= timedelta(0):
        return "expired"
    if remaining <= EXPIRING_SOON_THRESHOLD:
        return "expiring_soon"
    return "open"


def evaluate_conversation_diagnostics(
    inp: ConversationDiagnosticsInput,
) -> ConversationDiagnostics:
    """Xác định 1 kết luận & 1 nguyên nhân gốc chuẩn hóa cho hội thoại."""
    window_status = _evaluate_reply_window(inp.provider, inp.reply_window_expires_at, inp.now)
    budget = MicroUsdBudget(
        cap_micro=max(0, inp.daily_cost_cap_micro),
        spent_micro=max(0, inp.spent_today_micro),
    )

    automation_active = False
    status_code: AutomationStatusCode = "paused"
    reason_code: ConversationReasonCode

    if inp.conversation_status != "open":
        reason_code = "conversation_closed"
    elif inp.handling == "human":
        reason_code = "staff_handling"
    elif inp.handling == "waiting_human":
        reason_code = "waiting_human_handoff"
    elif not inp.ai_enabled:
        reason_code = "tenant_ai_disabled"
    elif budget.is_exhausted:
        reason_code = "daily_budget_exhausted"
    elif inp.agent_mode is None:
        reason_code = "no_agent_on_channel"
    elif inp.agent_mode == "manual":
        reason_code = "agent_mode_manual"
    elif window_status == "expired":
        reason_code = "reply_window_expired"
    elif inp.autopilot_intents > 0:
        automation_active = True
        status_code = "active_autopilot"
        reason_code = "autopilot_enabled"
    elif inp.agent_mode == "learning":
        automation_active = True
        status_code = "active_learning"
        reason_code = "learning_assisted"
    else:
        automation_active = True
        status_code = "active_shadow"
        reason_code = "shadow_draft_only"

    return ConversationDiagnostics(
        automation_active=automation_active,
        status_code=status_code,
        reason_code=reason_code,
        reply_window_status=window_status,
        reply_window_expires_at=inp.reply_window_expires_at,
        open_handoff_reason=inp.open_handoff_reason,
        pending_order_count=inp.pending_order_count,
        latest_run=inp.latest_run,
    )
