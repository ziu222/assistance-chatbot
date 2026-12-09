"""REST API cho phân hệ Workspace Readiness & Quick-Setup (Phase B2 BLL)."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.modules.workspace.application import quick_setup as uc
from app.modules.workspace.domain.readiness import WorkspaceReadiness
from app.shared.application.bll import ActorContext

router = APIRouter(prefix="/api/v1/workspace")


class QuickSetupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_name: str = Field(default="Trợ lý Atlas", min_length=1, max_length=100)
    daily_cap_usd: Decimal = Field(default=Decimal("5.00"), ge=0, le=500)
    enable_shadow: bool = True


def _readiness_json(r: WorkspaceReadiness) -> dict:
    return {
        "operational_state": r.operational_state,
        "active_blocker": (
            {
                "code": r.active_blocker.code,
                "target_view": r.active_blocker.target_view,
                "can_quick_fix": r.active_blocker.can_quick_fix,
            }
            if r.active_blocker
            else None
        ),
        "checklist": [
            {
                "id": item.id,
                "done": item.done,
                "target_view": item.target_view,
                "current_value": item.current_value,
                "target_value": item.target_value,
            }
            for item in r.checklist
        ],
        "completed_steps": r.completed_steps,
        "total_steps": r.total_steps,
        "budget": {
            "cap_micro": r.budget.cap_micro,
            "spent_micro": r.budget.spent_micro,
            "remaining_micro": r.budget.remaining_micro,
            "utilization_pct": r.budget.utilization_pct,
            "status": r.budget.status,
            "cap_usd": r.budget.format_cap_usd(),
            "spent_usd": r.budget.format_spent_usd(),
        },
        "metrics_today": {
            "open_conversations": r.open_conversations,
            "waiting_handoffs": r.waiting_handoffs,
            "pending_orders": r.pending_orders,
        },
        "can_run_quick_setup": r.can_run_quick_setup,
    }


def _actor_context(request: Request, actor: CurrentStaff) -> ActorContext:
    return ActorContext.from_raw(
        tenant_id=actor.tenant_id,
        user_id=actor.user_id,
        role=actor.role,
        trace_id=getattr(request.state, "trace_id", None),
    )


@router.get("/readiness")
async def get_readiness(request: Request, actor: CurrentStaff) -> dict:
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s:
        res = await uc.get_workspace_readiness(s, ctx)
    return _readiness_json(res)


@router.post("/quick-setup")
async def post_quick_setup(
    request: Request,
    body: QuickSetupIn,
    actor: CurrentStaff,
    _: Csrf,
) -> dict:
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s:
        async with s.begin():
            res = await uc.run_quick_setup(
                s,
                ctx,
                uc.QuickSetupCommand(
                    agent_name=body.agent_name,
                    daily_cap_usd=body.daily_cap_usd,
                    enable_shadow=body.enable_shadow,
                ),
            )
    return {
        "created_agent": res.created_agent,
        "promoted_to_shadow": res.promoted_to_shadow,
        "published_policy": res.published_policy,
        "enabled_ai": res.enabled_ai,
        "readiness": _readiness_json(res.readiness),
    }
