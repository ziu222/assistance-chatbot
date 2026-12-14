"""Tầng Application CQS cho Conversational OMS Lite (Phase B4 BLL)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.domain.oms import OmsDomainError
from app.modules.orders.infrastructure import staff_actions as repo
from app.shared.application.bll import (
    ActorContext,
    BusinessRuleViolation,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.shared.domain.rbac import Capability


def _translate_domain_error(exc: OmsDomainError) -> BusinessRuleViolation:
    if exc.kind == "conflict":
        return ResourceConflictError(exc.code, exc.message)
    if exc.kind == "not_found":
        return ResourceNotFoundError(exc.code, exc.message)
    return BusinessRuleViolation(exc.code, exc.message, details=exc.details)


@dataclass(frozen=True)
class ListOrdersQuery:
    statuses: list[str]
    conversation_id: UUID | None = None


@dataclass(frozen=True)
class GetOrderDetailQuery:
    order_id: UUID


@dataclass(frozen=True)
class UpdateOrderFieldsCommand:
    order_id: UUID
    customer: dict[str, str | None]
    quantity: int | None = None
    variant: str | None = None
    expected_version: int | None = None


@dataclass(frozen=True)
class ConfirmOrderCommand:
    order_id: UUID
    expected_version: int | None = None
    payment_method: Literal["cod", "bank_transfer"] | None = None
    staff_note: str | None = None
    allow_stale: bool = False


@dataclass(frozen=True)
class RedirectExternalOrderCommand:
    order_id: UUID
    external_url: str | None = None
    expected_version: int | None = None
    staff_note: str | None = None


@dataclass(frozen=True)
class CancelOrderCommand:
    order_id: UUID
    expected_version: int | None = None
    reason: str | None = None


class ListOrdersHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def handle(self, actor: ActorContext, query: ListOrdersQuery) -> list[dict[str, Any]]:
        actor.require(Capability.ORDER_READ)
        return await repo.list_requests(
            self._s,
            actor.tenant_id,
            query.statuses,
            conversation_id=query.conversation_id,
        )


class GetOrderDetailHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def handle(self, actor: ActorContext, query: GetOrderDetailQuery) -> dict[str, Any]:
        actor.require(Capability.ORDER_READ)
        out = await repo.get_request(self._s, actor.tenant_id, query.order_id)
        if out is None:
            raise ResourceNotFoundError("not_found", "Order request not found")
        return out


class UpdateOrderFieldsHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(
        self, actor: ActorContext, command: UpdateOrderFieldsCommand
    ) -> dict[str, Any]:
        actor.require(Capability.ORDER_FULFILL)
        try:
            out = await repo.edit_request(
                self._s,
                actor.tenant_id,
                command.order_id,
                customer=command.customer,
                quantity=command.quantity,
                variant=command.variant,
                actor_id=actor.user_id,
                expected_version=command.expected_version,
            )
        except OmsDomainError as exc:
            raise _translate_domain_error(exc) from exc
        if out is None:
            raise ResourceConflictError(
                "conflict", "Order request not found or already closed; reload"
            )
        return out


class ConfirmOrderHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(self, actor: ActorContext, command: ConfirmOrderCommand) -> dict[str, Any]:
        actor.require(Capability.ORDER_FULFILL)
        assert actor.user_id is not None
        try:
            out = await repo.confirm_request(
                self._s,
                actor.tenant_id,
                command.order_id,
                actor.user_id,
                expected_version=command.expected_version,
                payment_method=command.payment_method,
                staff_note=command.staff_note,
                allow_stale=command.allow_stale,
            )
        except OmsDomainError as exc:
            raise _translate_domain_error(exc) from exc
        if out is None:
            raise ResourceConflictError(
                "conflict", "Order request not found or already closed; reload"
            )
        return out


class RedirectExternalOrderHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(
        self, actor: ActorContext, command: RedirectExternalOrderCommand
    ) -> dict[str, Any]:
        actor.require(Capability.ORDER_FULFILL)
        assert actor.user_id is not None
        try:
            out = await repo.redirect_external_request(
                self._s,
                actor.tenant_id,
                command.order_id,
                actor.user_id,
                external_url=command.external_url,
                expected_version=command.expected_version,
                staff_note=command.staff_note,
            )
        except OmsDomainError as exc:
            raise _translate_domain_error(exc) from exc
        if out is None:
            raise ResourceConflictError(
                "conflict", "Order request not found or already closed; reload"
            )
        return out


class CancelOrderHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(self, actor: ActorContext, command: CancelOrderCommand) -> None:
        actor.require(Capability.ORDER_FULFILL)
        assert actor.user_id is not None
        try:
            ok = await repo.cancel_request(
                self._s,
                actor.tenant_id,
                command.order_id,
                actor.user_id,
                expected_version=command.expected_version,
                reason=command.reason,
            )
        except OmsDomainError as exc:
            raise _translate_domain_error(exc) from exc
        if not ok:
            raise ResourceConflictError(
                "conflict", "Order request not found or already closed; reload"
            )
