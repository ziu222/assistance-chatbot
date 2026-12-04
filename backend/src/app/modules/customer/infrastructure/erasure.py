"""Xóa dữ liệu cá nhân (PII) theo yêu cầu khách (§16.8): SQL thẳng, lọc tenant_id."""

import json
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.customer.infrastructure.links import delete_links_for_customer
from app.shared.infrastructure.signals import record_signal

ERASED_PLACEHOLDER = "[Đã xóa dữ liệu theo yêu cầu]"
ERASED_CUSTOMER_NAME = "Khách đã xóa dữ liệu"
EVENT_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class ErasureResult:
    customer_id: UUID
    conversations_closed: int
    messages_erased: int
    orders_purged: int
    links_removed: int = 0


async def erase_customer_pii(
    s: AsyncSession, *, tenant_id: UUID, customer_id: UUID, actor_id: UUID
) -> ErasureResult | None:
    """Xóa PII của khách trên toàn bộ hội thoại, tin nhắn, phiếu đặt hàng và ticket trong 1 tx."""
    exists = (
        await s.execute(
            text("SELECT id FROM customers WHERE tenant_id = :t AND id = :cid FOR UPDATE"),
            {"t": tenant_id, "cid": customer_id},
        )
    ).first()
    if exists is None:
        return None

    await s.execute(
        text("UPDATE customers SET display_name = :name WHERE tenant_id = :t AND id = :cid"),
        {"name": ERASED_CUSTOMER_NAME, "t": tenant_id, "cid": customer_id},
    )
    await s.execute(
        text(
            "UPDATE channel_identities SET scoped_external_id = 'erased:' || id::text "
            "WHERE tenant_id = :t AND customer_id = :cid"
        ),
        {"t": tenant_id, "cid": customer_id},
    )
    links_removed = await delete_links_for_customer(s, tenant_id=tenant_id, customer_id=customer_id)

    conv_ids = list(
        (
            await s.execute(
                text(
                    "SELECT id FROM conversations "
                    "WHERE tenant_id = :t AND customer_id = :cid FOR UPDATE"
                ),
                {"t": tenant_id, "cid": customer_id},
            )
        ).scalars()
    )
    if not conv_ids:
        return ErasureResult(customer_id, 0, 0, 0, links_removed)

    conv_res = await s.execute(
        text(
            "UPDATE conversations SET status = 'closed', handling = 'bot', "
            "closed_at = COALESCE(closed_at, now()), last_message_preview = :ph, "
            "version = version + 1, updated_at = now() "
            "WHERE tenant_id = :t AND id = ANY(:cids)"
        ),
        {"t": tenant_id, "cids": conv_ids, "ph": ERASED_PLACEHOLDER},
    )
    msg_res = await s.execute(
        text(
            "UPDATE messages SET content = :ph "
            "WHERE tenant_id = :t AND conversation_id = ANY(:cids)"
        ),
        {"t": tenant_id, "cids": conv_ids, "ph": ERASED_PLACEHOLDER},
    )
    await s.execute(
        text(
            "UPDATE handoff_requests SET status = CASE WHEN status IN ('open', 'claimed') "
            "THEN 'resolved' ELSE status END, closed_at = COALESCE(closed_at, now()), "
            "summary = NULL, reason = NULL "
            "WHERE tenant_id = :t AND conversation_id = ANY(:cids)"
        ),
        {"t": tenant_id, "cids": conv_ids},
    )
    ord_res = await s.execute(
        text(
            "UPDATE order_requests SET customer_fields = '{}'::jsonb, "
            "pii_purged_at = COALESCE(pii_purged_at, now()) "
            "WHERE tenant_id = :t AND conversation_id = ANY(:cids)"
        ),
        {"t": tenant_id, "cids": conv_ids},
    )

    await record_signal(
        s,
        tenant_id,
        conv_ids[0],
        "customer_pii_erased",
        {"customer_id": str(customer_id), "erased_by": str(actor_id)},
    )
    for cid in conv_ids:
        payload = {
            "v": EVENT_SCHEMA_VERSION,
            "event_type": "conversation.updated",
            "tenant_id": str(tenant_id),
            "conversation_id": str(cid),
        }
        await s.execute(
            text(
                "INSERT INTO outbox_events (tenant_id, aggregate_type, aggregate_id, "
                "event_type, payload) VALUES (:t, 'conversation', :c, 'conversation.updated', "
                "CAST(:p AS jsonb))"
            ),
            {"t": tenant_id, "c": cid, "p": json.dumps(payload)},
        )

    return ErasureResult(
        customer_id=customer_id,
        conversations_closed=int(conv_res.rowcount or 0),
        messages_erased=int(msg_res.rowcount or 0),
        orders_purged=int(ord_res.rowcount or 0),
        links_removed=links_removed,
    )
