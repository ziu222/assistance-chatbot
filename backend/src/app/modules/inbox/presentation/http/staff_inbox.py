"""REST inbox cho nhân viên (thiết kế §7.2). Tenant luôn lấy từ session, không từ tham số.

Conversation của tenant khác trả 404 (không phải 403) để không lộ sự tồn tại.
"""

import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.modules.conversation.application.staff_conversation import (
    ChannelSendBlocked,
    ConversationClosed,
    ConversationNotFound,
    DuplicateClientMessageId,
    MarkConversationRead,
    SendStaffMessage,
)
from app.modules.conversation.infrastructure.unit_of_work import SqlConversationUnitOfWork
from app.modules.customer.domain.links import MAX_LINK_NOTE_LEN, SelfLinkError
from app.modules.customer.infrastructure.erasure import erase_customer_pii
from app.modules.customer.infrastructure.links import (
    CustomerNotFound,
    customer_exists,
    link_customers,
    list_linked_customers,
    unlink_customers,
)
from app.modules.identity.domain.authorization import StaffActor, authorize
from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.modules.inbox.infrastructure import lifecycle, queries
from app.modules.integration.domain.normalization import (
    InvalidInboundMessage,
    normalize_text,
    validate_client_message_id,
)
from app.modules.learning.infrastructure.drafts import discard_shown_draft, record_use
from app.modules.outbound.infrastructure.monitoring import record_staff_correction_if_applicable
from app.shared.application.errors import TransientDatabaseError
from app.shared.domain.localization import validate_conversation_locale
from app.shared.domain.tenant import TenantContext
from app.shared.presentation.http_errors import ApiError

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/conversations")
customers_router = APIRouter(prefix="/api/v1/customers")


def _not_found() -> ApiError:
    return ApiError(404, "not_found", "Conversation not found")


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_message_id: str = Field(max_length=64)
    text: str = Field(max_length=16_000)
    draft_id: UUID | None = None  # chế độ Learning: nhân viên bấm Dùng/Sửa nháp này (thiết kế 05)


class LinkCustomerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    other_customer_id: UUID
    note: str | None = Field(default=None, max_length=MAX_LINK_NOTE_LEN)


class ConversationLocaleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    locale: str | None = Field(default=None, min_length=2, max_length=32)


def _ctx(actor: StaffActor, action: str) -> TenantContext:
    if not authorize(actor, action, actor.tenant_id):
        raise ApiError(403, "forbidden", "Not allowed")
    return TenantContext(actor.tenant_id)


def _uow(request: Request):
    factory = request.app.state.session_factory
    return lambda: SqlConversationUnitOfWork(factory)


@router.get("/workbench-summary")
async def get_workbench_summary(request: Request, actor: CurrentStaff) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        return await queries.workbench_summary(s, ctx)


@router.get("")
async def list_conversations(
    request: Request,
    actor: CurrentStaff,
    status: Literal["open", "closed"] | None = None,
    provider: Literal[
        "webchat", "messenger", "zalo_oa", "shopee", "tiktok", "pancake_shopee", "pancake_tiktok"
    ]
    | None = None,
    queue: Literal["needs_attention", "pending_orders", "ai_handling"] | None = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        try:
            rows, next_cursor = await queries.list_conversations(
                s,
                ctx,
                status=status,
                provider=provider,
                queue=queue,
                cursor=cursor,
                limit=limit,
            )
        except queries.InvalidCursor as exc:
            raise ApiError(422, "invalid_request", "Invalid cursor") from exc
    return {"items": [queries.conversation_json(r) for r in rows], "next_cursor": next_cursor}


@router.get("/{conversation_id}/diagnostics")
async def get_conversation_diagnostics(
    conversation_id: UUID, request: Request, actor: CurrentStaff
) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        diag = await queries.get_conversation_diagnostics(s, ctx, conversation_id)
    if diag is None:
        raise _not_found()
    return queries.diagnostics_json(diag)


@router.get("/{conversation_id}")
async def get_conversation(conversation_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        row = await queries.get_conversation(s, ctx, conversation_id)
    if row is None:
        raise _not_found()
    return queries.conversation_json(row)


@router.post("/{conversation_id}/close", dependencies=[Csrf])
async def close_conversation(conversation_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    ctx = _ctx(actor, "conversation.reply")
    async with request.app.state.session_factory() as s, s.begin():
        ok = await lifecycle.close_conversation(s, ctx, conversation_id)
        if not ok:
            raise _not_found()
        row = await queries.get_conversation(s, ctx, conversation_id)
    assert row is not None
    return queries.conversation_json(row)


@router.patch("/{conversation_id}/locale", dependencies=[Csrf])
async def update_conversation_locale(
    conversation_id: UUID, body: ConversationLocaleIn, request: Request, actor: CurrentStaff
) -> dict:
    """Nhân viên ghim tay ngôn ngữ hội thoại (`locale_source = 'staff_override'`) hoặc gỡ ghim."""
    ctx = _ctx(actor, "conversation.reply")
    try:
        locale = validate_conversation_locale(body.locale)
    except ValueError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from exc
    async with request.app.state.session_factory() as s, s.begin():
        ok = await lifecycle.set_conversation_locale(s, ctx, conversation_id, locale=locale)
        if not ok:
            raise _not_found()
        row = await queries.get_conversation(s, ctx, conversation_id)
    assert row is not None
    return queries.conversation_json(row)


@router.post("/{conversation_id}/reopen", dependencies=[Csrf])
async def reopen_conversation(conversation_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    ctx = _ctx(actor, "conversation.reply")
    async with request.app.state.session_factory() as s, s.begin():
        ok = await lifecycle.reopen_conversation(s, ctx, conversation_id)
        if not ok:
            raise _not_found()
        row = await queries.get_conversation(s, ctx, conversation_id)
    assert row is not None
    return queries.conversation_json(row)


@router.get("/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    request: Request,
    actor: CurrentStaff,
    after_sequence: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        if await queries.get_conversation(s, ctx, conversation_id) is None:
            raise _not_found()
        rows = await queries.list_messages(s, ctx, conversation_id, after_sequence, limit + 1)
    return {
        "messages": [
            {
                "id": str(m.id),
                "sequence": m.sequence,
                "direction": m.direction,
                "sender_type": m.sender_type,
                "sender_ref": m.sender_ref,
                "text": m.content,
                "status": m.status,
                "delivery_status": m.delivery_status,
                "occurred_at": m.occurred_at.isoformat(),
                "client_message_id": m.external_message_id,
            }
            for m in rows[:limit]
        ],
        "has_more": len(rows) > limit,
    }


@router.post("/{conversation_id}/messages", dependencies=[Csrf])
async def reply(
    conversation_id: UUID, body: ReplyIn, request: Request, actor: CurrentStaff
) -> JSONResponse:
    ctx = _ctx(actor, "conversation.reply")
    try:
        client_message_id = validate_client_message_id(body.client_message_id)
        text = normalize_text(body.text)
    except InvalidInboundMessage as exc:
        raise ApiError(422, "invalid_request", str(exc)) from exc
    try:
        result = await SendStaffMessage(_uow(request))(
            ctx,
            conversation_id,
            user_id=actor.user_id,
            client_message_id=client_message_id,
            text=text,
            trace_id=request.state.trace_id,
        )
    except ConversationNotFound as exc:
        raise _not_found() from exc
    except ConversationClosed as exc:
        raise ApiError(409, "conversation_closed", "Conversation is closed") from exc
    except ChannelSendBlocked as exc:
        if exc.reason == "message_too_long":
            raise ApiError(422, "message_too_long", "Message exceeds channel max length") from exc
        raise ApiError(409, exc.reason, f"Channel blocked send: {exc.reason}") from exc
    except DuplicateClientMessageId as exc:
        raise ApiError(409, "duplicate_client_message_id", "client_message_id reused") from exc
    except TransientDatabaseError as exc:
        raise ApiError(503, "busy", "Please retry", {"Retry-After": "1"}) from exc
    draft_action = None
    if result.created:
        # Không chung transaction với tin nhắn (ponytail ở learning.infrastructure.drafts): lỗi ở
        # đây chỉ làm mất một bản ghi học, không ảnh hưởng tin đã gửi.
        try:
            async with request.app.state.session_factory() as s, s.begin():
                if body.draft_id:
                    draft_action = await record_use(
                        s, ctx.tenant_id, conversation_id, body.draft_id,
                        message_id=result.message_id, sent=text, used=True, user_id=actor.user_id,
                    )  # fmt: skip
                else:
                    draft_action = await discard_shown_draft(
                        s, ctx.tenant_id, conversation_id, result.message_id, result.sequence,
                        actor.user_id,
                    )  # fmt: skip
                await record_staff_correction_if_applicable(
                    s,
                    ctx.tenant_id,
                    conversation_id,
                    staff_sequence=result.sequence,
                    staff_text=text,
                )
        except Exception:
            log.exception("could not record draft use")
    return JSONResponse(
        {
            "message_id": str(result.message_id),
            "sequence": result.sequence,
            "conversation_id": str(result.conversation_id),
            "draft_action": draft_action,
        },
        status_code=201 if result.created else 200,
    )


@router.post("/{conversation_id}/read", status_code=204, dependencies=[Csrf])
async def mark_read(conversation_id: UUID, request: Request, actor: CurrentStaff) -> None:
    ctx = _ctx(actor, "conversation.reply")
    try:
        await MarkConversationRead(_uow(request))(
            ctx, conversation_id, trace_id=request.state.trace_id
        )
    except ConversationNotFound as exc:
        raise _not_found() from exc
    except TransientDatabaseError as exc:
        raise ApiError(503, "busy", "Please retry", {"Retry-After": "1"}) from exc


@customers_router.post("/{customer_id}/erase-pii", dependencies=[Csrf])
async def erase_pii(customer_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    ctx = _ctx(actor, "customer.erase_pii")
    async with request.app.state.session_factory() as s, s.begin():
        result = await erase_customer_pii(
            s, tenant_id=ctx.tenant_id, customer_id=customer_id, actor_id=actor.user_id
        )
    if result is None:
        raise ApiError(404, "not_found", "Customer not found")
    return {
        "customer_id": str(result.customer_id),
        "conversations_closed": result.conversations_closed,
        "messages_erased": result.messages_erased,
        "orders_purged": result.orders_purged,
        "links_removed": result.links_removed,
    }


@customers_router.post("/{customer_id}/links", dependencies=[Csrf])
async def create_customer_link(
    customer_id: UUID, body: LinkCustomerIn, request: Request, actor: CurrentStaff
) -> JSONResponse:
    ctx = _ctx(actor, "conversation.reply")
    try:
        async with request.app.state.session_factory() as s, s.begin():
            link, created = await link_customers(
                s,
                tenant_id=ctx.tenant_id,
                customer_id=customer_id,
                other_customer_id=body.other_customer_id,
                actor_id=actor.user_id,
                note=body.note,
            )
    except SelfLinkError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from exc
    except CustomerNotFound as exc:
        raise ApiError(404, "not_found", "Customer not found") from exc
    return JSONResponse(
        {
            "customer_a_id": str(link.customer_a_id),
            "customer_b_id": str(link.customer_b_id),
            "note": link.note,
            "created_by": str(link.created_by) if link.created_by else None,
            "created_at": link.created_at.isoformat(),
        },
        status_code=201 if created else 200,
    )


@customers_router.delete(
    "/{customer_id}/links/{other_customer_id}", status_code=204, dependencies=[Csrf]
)
async def delete_customer_link(
    customer_id: UUID, other_customer_id: UUID, request: Request, actor: CurrentStaff
) -> None:
    ctx = _ctx(actor, "conversation.reply")
    try:
        async with request.app.state.session_factory() as s, s.begin():
            removed = await unlink_customers(
                s,
                tenant_id=ctx.tenant_id,
                customer_id=customer_id,
                other_customer_id=other_customer_id,
                actor_id=actor.user_id,
            )
    except SelfLinkError as exc:
        raise ApiError(422, "invalid_request", str(exc)) from exc
    if not removed:
        raise ApiError(404, "not_found", "Customer link not found")


@customers_router.get("/{customer_id}/linked-conversations")
async def get_linked_conversations(
    customer_id: UUID,
    request: Request,
    actor: CurrentStaff,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    ctx = _ctx(actor, "conversation.read")
    async with request.app.state.session_factory() as s:
        if not await customer_exists(s, tenant_id=ctx.tenant_id, customer_id=customer_id):
            raise ApiError(404, "not_found", "Customer not found")
        linked = await list_linked_customers(s, tenant_id=ctx.tenant_id, customer_id=customer_id)
        convs = await queries.list_linked_conversations(s, ctx, customer_id, limit=limit)
    return {
        "linked_customers": [
            {
                "customer_id": str(item.customer_id),
                "display_name": item.display_name,
                "note": item.note,
                "created_by": str(item.created_by) if item.created_by else None,
                "created_at": item.created_at.isoformat(),
            }
            for item in linked
        ],
        "conversations": [queries.conversation_json(r) for r in convs],
    }
