"""REST quy trình đặt hàng (thiết kế 03 §4.2–§4.3, §7): xem, gợi ý, phát hành, khôi phục."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict

from app.modules.identity.domain.authorization import StaffActor, authorize
from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.modules.knowledge.infrastructure.releases import active_snapshot
from app.modules.orders.domain.learning import (
    DEFAULT_WINDOW_DAYS,
    SuggestionAction,
    apply_flow_suggestion,
)
from app.modules.orders.domain.order_flow import Field_, OrderFlowConfig
from app.modules.orders.domain.suggest import suggest_order_flow
from app.modules.orders.infrastructure.learning import get_learning_suggestions
from app.modules.orders.infrastructure.repository import (
    current_flow,
    list_releases,
    publish_flow,
    restore_flow,
)
from app.shared.infrastructure.signals import record_signal
from app.shared.presentation.http_errors import ApiError

router = APIRouter(prefix="/api/v1/order-flow")


class ApplySuggestionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: SuggestionAction
    field: Field_


def _require(actor: StaffActor, action: str) -> UUID:
    if not authorize(actor, action, actor.tenant_id):
        raise ApiError(403, "forbidden", "Not allowed")
    return actor.tenant_id


async def _state(request: Request, tenant_id: UUID) -> dict:
    async with request.app.state.session_factory() as s:
        current = await current_flow(s, tenant_id)
        releases = await list_releases(s, tenant_id)
    return {
        # Chưa phát hành lần nào ⇒ trả bản mặc định (chưa bật) để màn hình có sẵn giá trị gợi ý.
        "current": current.number if current else None,
        "config": (current.config if current else OrderFlowConfig(enabled=False)).model_dump(),
        "releases": releases,
    }


@router.get("")
async def get_flow(request: Request, actor: CurrentStaff) -> dict:
    return await _state(request, _require(actor, "knowledge.read"))


@router.post("/releases", dependencies=[Csrf])
async def publish(body: OrderFlowConfig, request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s, s.begin():
        await publish_flow(s, tenant_id, body, actor.user_id)
    return await _state(request, tenant_id)


@router.post("/suggest", dependencies=[Csrf])
async def suggest(request: Request, actor: CurrentStaff) -> dict:
    """Bản nháp điền sẵn từ tri thức đã duyệt, đè lên cấu hình hiện tại. Không phát hành."""
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s:
        current = await current_flow(s, tenant_id)
        snapshot = await active_snapshot(s, tenant_id)
    out = suggest_order_flow(snapshot, current.config if current else OrderFlowConfig())
    return {
        "suggested": out.config.model_dump(),
        "filled": list(out.filled),
        "sources": [{"type": t, "id": i} for t, i in out.sources],
    }


@router.post("/releases/{number}/restore", dependencies=[Csrf])
async def restore(number: int, request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s, s.begin():
        if not await restore_flow(s, tenant_id, number):
            raise ApiError(404, "not_found", "Not found")
    return await _state(request, tenant_id)


@router.get("/learning-suggestions")
async def learning_suggestions(
    request: Request,
    actor: CurrentStaff,
    days: Annotated[int, Query(ge=1, le=90)] = DEFAULT_WINDOW_DAYS,
) -> dict:
    """Gợi ý thêm/bớt trường bắt buộc tổng hợp từ tín hiệu `order_confirmed` gần đây."""
    tenant_id = _require(actor, "knowledge.read")
    async with request.app.state.session_factory() as s:
        return await get_learning_suggestions(s, tenant_id, window_days=days)


@router.post("/learning-suggestions/apply", dependencies=[Csrf])
async def apply_learning_suggestion(
    body: ApplySuggestionIn, request: Request, actor: CurrentStaff
) -> dict:
    """Chủ shop duyệt gợi ý học quy trình ⇒ phát hành bản `OrderFlow` mới."""
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s, s.begin():
        current = await current_flow(s, tenant_id)
        base = current.config if current else OrderFlowConfig()
        try:
            updated = apply_flow_suggestion(base, body.action, body.field)
        except ValueError as exc:
            raise ApiError(422, "invalid_request", str(exc)) from exc
        await publish_flow(s, tenant_id, updated, actor.user_id)
        await record_signal(
            s,
            tenant_id,
            None,
            "order_flow_suggestion_applied",
            {"action": body.action, "field": body.field, "actor_id": str(actor.user_id)},
        )
    return await _state(request, tenant_id)
