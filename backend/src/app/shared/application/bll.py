"""Khung nền tảng Tầng Nghiệp vụ (Application BLL): ActorContext, Exceptions & CQS Protocols."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TypeVar
from uuid import UUID

from app.shared.domain.rbac import Capability, Role, has_capability, parse_role


@dataclass(frozen=True)
class ActorContext:
    """Ngữ cảnh người thực hiện bắt buộc cho mọi Command/Query ở tầng BLL."""

    tenant_id: UUID
    user_id: UUID | None
    role: Role
    trace_id: str | None = None

    @classmethod
    def from_raw(
        cls,
        *,
        tenant_id: UUID,
        user_id: UUID | None,
        role: str | Role,
        trace_id: str | None = None,
    ) -> ActorContext:
        return cls(
            tenant_id=tenant_id,
            user_id=user_id,
            role=parse_role(role),
            trace_id=trace_id,
        )

    def can(self, capability: Capability) -> bool:
        return has_capability(self.role, capability)

    def require(self, capability: Capability, message: str = "Insufficient permissions") -> None:
        if not self.can(capability):
            raise PermissionDeniedError(code="forbidden", message=message)


class BusinessRuleViolation(Exception):
    """Vi phạm quy tắc nghiệp vụ ở tầng Domain/Application (độc lập với HTTP/FastAPI)."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        status: int = 422,
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details


class PermissionDeniedError(BusinessRuleViolation):
    def __init__(self, code: str = "forbidden", message: str = "Insufficient permissions") -> None:
        super().__init__(code, message, status=403)


class ResourceNotFoundError(BusinessRuleViolation):
    def __init__(self, code: str = "not_found", message: str = "Resource not found") -> None:
        super().__init__(code, message, status=404)


class ResourceConflictError(BusinessRuleViolation):
    def __init__(self, code: str = "version_conflict", message: str = "Resource conflict") -> None:
        super().__init__(code, message, status=409)


CmdT = TypeVar("CmdT", contravariant=True)
QryT = TypeVar("QryT", contravariant=True)
ResT = TypeVar("ResT", covariant=True)


class CommandHandler(Protocol[CmdT, ResT]):
    """Hợp đồng cho mọi Command thay đổi trạng thái nghiệp vụ (kèm UoW + Audit + Outbox)."""

    async def execute(self, actor: ActorContext, command: CmdT) -> ResT: ...


class QueryHandler(Protocol[QryT, ResT]):
    """Hợp đồng cho mọi Query tổng hợp Read-Model (không gây tác dụng phụ)."""

    async def handle(self, actor: ActorContext, query: QryT) -> ResT: ...
