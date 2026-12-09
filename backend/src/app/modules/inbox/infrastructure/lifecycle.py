"""Đóng và mở lại hội thoại (thiết kế bước 1 §823): SQL thẳng, mọi câu lọc tenant_id."""

import json
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.domain.tenant import TenantContext

EVENT_SCHEMA_VERSION = 1


async def _emit_updated(s: AsyncSession, tenant_id: UUID, conversation_id: UUID) -> None:
    payload = {
        "v": EVENT_SCHEMA_VERSION,
        "event_type": "conversation.updated",
        "tenant_id": str(tenant_id),
        "conversation_id": str(conversation_id),
    }
    await s.execute(
        text(
            "INSERT INTO outbox_events (tenant_id, aggregate_type, aggregate_id, event_type, "
            "payload) VALUES (:t, 'conversation', :c, 'conversation.updated', CAST(:p AS jsonb))"
        ),
        {"t": tenant_id, "c": conversation_id, "p": json.dumps(payload)},
    )


async def close_conversation(s: AsyncSession, ctx: TenantContext, conversation_id: UUID) -> bool:
    """Đóng hội thoại và đóng luôn ticket đang mở (nếu có). Idempotent; False nếu không thấy."""
    row = (
        await s.execute(
            text("SELECT status FROM conversations WHERE tenant_id = :t AND id = :c FOR UPDATE"),
            {"t": ctx.tenant_id, "c": conversation_id},
        )
    ).first()
    if row is None:
        return False
    if row[0] == "closed":
        return True
    await s.execute(
        text(
            "UPDATE conversations SET status = 'closed', handling = 'bot', closed_at = now(), "
            "version = version + 1, updated_at = now() WHERE tenant_id = :t AND id = :c"
        ),
        {"t": ctx.tenant_id, "c": conversation_id},
    )
    await s.execute(
        text(
            "UPDATE handoff_requests SET status = 'resolved', closed_at = now() "
            "WHERE tenant_id = :t AND conversation_id = :c AND status IN ('open', 'claimed')"
        ),
        {"t": ctx.tenant_id, "c": conversation_id},
    )
    await _emit_updated(s, ctx.tenant_id, conversation_id)
    return True


async def reopen_conversation(s: AsyncSession, ctx: TenantContext, conversation_id: UUID) -> bool:
    """Mở lại hội thoại đã đóng. Idempotent; False nếu không tồn tại."""
    row = (
        await s.execute(
            text("SELECT status FROM conversations WHERE tenant_id = :t AND id = :c FOR UPDATE"),
            {"t": ctx.tenant_id, "c": conversation_id},
        )
    ).first()
    if row is None:
        return False
    if row[0] == "open":
        return True
    await s.execute(
        text(
            "UPDATE conversations SET status = 'open', closed_at = NULL, "
            "version = version + 1, updated_at = now() WHERE tenant_id = :t AND id = :c"
        ),
        {"t": ctx.tenant_id, "c": conversation_id},
    )
    await _emit_updated(s, ctx.tenant_id, conversation_id)
    return True


async def set_conversation_locale(
    s: AsyncSession, ctx: TenantContext, conversation_id: UUID, *, locale: str | None
) -> bool:
    """Ghim tay ngôn ngữ hội thoại (`staff_override`) hoặc gỡ ghim (`default`)."""
    source = "staff_override" if locale is not None else "default"
    res = await s.execute(
        text(
            "UPDATE conversations SET locale = :loc, locale_source = :src, "
            "locale_updated_at = now(), updated_at = now() "
            "WHERE tenant_id = :t AND id = :c"
        ),
        {"loc": locale, "src": source, "t": ctx.tenant_id, "c": conversation_id},
    )
    if res.rowcount == 0:
        return False
    await _emit_updated(s, ctx.tenant_id, conversation_id)
    return True
