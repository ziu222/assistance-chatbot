"""REST phiếu đặt hàng cho nhân viên (thiết kế 03 §5.3 & Phase B4 OMS Lite)."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.modules.identity.domain.authorization import StaffActor
from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.modules.orders.application.oms import (
    CancelOrderCommand,
    CancelOrderHandler,
    ConfirmOrderCommand,
    ConfirmOrderHandler,
    GetOrderDetailHandler,
    GetOrderDetailQuery,
    ListOrdersHandler,
    ListOrdersQuery,
    RedirectExternalOrderCommand,
    RedirectExternalOrderHandler,
    UpdateOrderFieldsCommand,
    UpdateOrderFieldsHandler,
)
from app.shared.application.bll import ActorContext

router = APIRouter(prefix="/api/v1/order-requests")
Status = Literal[
    "collecting",
    "ready",
    "confirmed",
    "redirected_external",
    "cancelled",
    "expired",
]


def _actor_context(request: Request, actor: StaffActor) -> ActorContext:
    return ActorContext.from_raw(
        tenant_id=actor.tenant_id,
        user_id=actor.user_id,
        role=actor.role,
        trace_id=getattr(request.state, "trace_id", None),
    )


class CustomerPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, pattern=r"^0\d{9}$")
    address: str | None = Field(default=None, max_length=300)
    delivery_time: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=300)


class OrderPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    customer: CustomerPatch | None = None
    quantity: int | None = Field(default=None, ge=1, le=999)
    variant: str | None = Field(default=None, max_length=100)
    expected_version: int | None = Field(default=None, ge=1)


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int | None = Field(default=None, ge=1)
    payment_method: Literal["cod", "bank_transfer"] | None = None
    staff_note: str | None = Field(default=None, max_length=300)
    allow_stale: bool = False


class RedirectIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_url: str | None = Field(default=None, max_length=500)
    expected_version: int | None = Field(default=None, ge=1)
    staff_note: str | None = Field(default=None, max_length=300)


class CancelIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int | None = Field(default=None, ge=1)
    reason: str | None = Field(default=None, max_length=300)


@router.get("")
async def list_(
    request: Request,
    actor: CurrentStaff,
    status: list[Status] = Query(default=["ready", "collecting"]),  # noqa: B008
    conversation_id: UUID | None = None,
) -> dict:
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s:
        items = await ListOrdersHandler(s).handle(
            ctx, ListOrdersQuery(statuses=list(status), conversation_id=conversation_id)
        )
    return {"items": items}


@router.get("/{request_id}")
async def detail(request_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s:
        return await GetOrderDetailHandler(s).handle(ctx, GetOrderDetailQuery(order_id=request_id))


@router.patch("/{request_id}", dependencies=[Csrf])
async def edit(request_id: UUID, body: OrderPatch, request: Request, actor: CurrentStaff) -> dict:
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s, s.begin():
        return await UpdateOrderFieldsHandler(s).execute(
            ctx,
            UpdateOrderFieldsCommand(
                order_id=request_id,
                # Chỉ trường nhân viên gửi lên; gửi null = xóa trường đó.
                customer=body.customer.model_dump(exclude_unset=True) if body.customer else {},
                quantity=body.quantity,
                variant=body.variant,
                expected_version=body.expected_version,
            ),
        )


@router.post("/{request_id}/confirm", dependencies=[Csrf])
async def confirm(
    request_id: UUID,
    request: Request,
    actor: CurrentStaff,
    body: ConfirmIn | None = None,
) -> dict:
    ctx = _actor_context(request, actor)
    b = body or ConfirmIn()
    async with request.app.state.session_factory() as s, s.begin():
        order = await ConfirmOrderHandler(s).execute(
            ctx,
            ConfirmOrderCommand(
                order_id=request_id,
                expected_version=b.expected_version,
                payment_method=b.payment_method,
                staff_note=b.staff_note,
                allow_stale=b.allow_stale,
            ),
        )
    return {"ok": True, "order": order}


@router.post("/{request_id}/redirect", dependencies=[Csrf])
async def redirect_external(
    request_id: UUID,
    request: Request,
    actor: CurrentStaff,
    body: RedirectIn | None = None,
) -> dict:
    ctx = _actor_context(request, actor)
    b = body or RedirectIn()
    async with request.app.state.session_factory() as s, s.begin():
        order = await RedirectExternalOrderHandler(s).execute(
            ctx,
            RedirectExternalOrderCommand(
                order_id=request_id,
                external_url=b.external_url,
                expected_version=b.expected_version,
                staff_note=b.staff_note,
            ),
        )
    return {"ok": True, "order": order}


@router.post("/{request_id}/cancel", dependencies=[Csrf])
async def cancel(
    request_id: UUID,
    request: Request,
    actor: CurrentStaff,
    body: CancelIn | None = None,
) -> dict:
    ctx = _actor_context(request, actor)
    b = body or CancelIn()
    async with request.app.state.session_factory() as s, s.begin():
        await CancelOrderHandler(s).execute(
            ctx,
            CancelOrderCommand(
                order_id=request_id,
                expected_version=b.expected_version,
                reason=b.reason,
            ),
        )
    return {"ok": True}
