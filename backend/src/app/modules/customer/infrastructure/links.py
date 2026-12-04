"""Truy vấn và ghi nhận liên kết khách hàng chéo kênh (`customer_links`, 1 bậc, lọc tenant_id)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.customer.domain.links import canonical_pair, normalize_link_note
from app.shared.infrastructure.signals import record_signal


class CustomerNotFound(LookupError):
    """Một trong hai khách hàng không tồn tại trong tenant hiện tại."""


@dataclass(frozen=True)
class CustomerLinkRow:
    customer_a_id: UUID
    customer_b_id: UUID
    note: str | None
    created_by: UUID | None
    created_at: datetime


@dataclass(frozen=True)
class LinkedCustomerRow:
    customer_id: UUID
    display_name: str
    note: str | None
    created_by: UUID | None
    created_at: datetime


async def customer_exists(s: AsyncSession, *, tenant_id: UUID, customer_id: UUID) -> bool:
    row = (
        await s.execute(
            text("SELECT 1 FROM customers WHERE tenant_id = :t AND id = :cid"),
            {"t": tenant_id, "cid": customer_id},
        )
    ).first()
    return row is not None


async def link_customers(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    other_customer_id: UUID,
    actor_id: UUID,
    note: str | None = None,
) -> tuple[CustomerLinkRow, bool]:
    """Tạo liên kết đối xứng 1 bậc giữa hai khách cùng tenant. Idempotent nếu đã nối."""
    a, b = canonical_pair(customer_id, other_customer_id)
    cleaned_note = normalize_link_note(note)

    found = (
        await s.execute(
            text("SELECT count(*) FROM customers WHERE tenant_id = :t AND id IN (:a, :b)"),
            {"t": tenant_id, "a": a, "b": b},
        )
    ).scalar_one()
    if int(found) != 2:
        raise CustomerNotFound("Customer not found")

    inserted = (
        await s.execute(
            text(
                "INSERT INTO customer_links "
                "(tenant_id, customer_a_id, customer_b_id, note, created_by) "
                "VALUES (:t, :a, :b, :note, :actor) "
                "ON CONFLICT (tenant_id, customer_a_id, customer_b_id) DO NOTHING "
                "RETURNING customer_a_id, customer_b_id, note, created_by, created_at"
            ),
            {"t": tenant_id, "a": a, "b": b, "note": cleaned_note, "actor": actor_id},
        )
    ).first()

    if inserted is not None:
        await record_signal(
            s,
            tenant_id,
            None,
            "customer_linked",
            {
                "customer_a_id": str(a),
                "customer_b_id": str(b),
                "actor_id": str(actor_id),
            },
        )
        return (
            CustomerLinkRow(
                customer_a_id=inserted.customer_a_id,
                customer_b_id=inserted.customer_b_id,
                note=inserted.note,
                created_by=inserted.created_by,
                created_at=inserted.created_at,
            ),
            True,
        )

    existing = (
        await s.execute(
            text(
                "SELECT customer_a_id, customer_b_id, note, created_by, created_at "
                "FROM customer_links "
                "WHERE tenant_id = :t AND customer_a_id = :a AND customer_b_id = :b"
            ),
            {"t": tenant_id, "a": a, "b": b},
        )
    ).one()
    return (
        CustomerLinkRow(
            customer_a_id=existing.customer_a_id,
            customer_b_id=existing.customer_b_id,
            note=existing.note,
            created_by=existing.created_by,
            created_at=existing.created_at,
        ),
        False,
    )


async def unlink_customers(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    other_customer_id: UUID,
    actor_id: UUID,
) -> bool:
    """Gỡ liên kết giữa hai khách cùng tenant. Trả True nếu có bản ghi bị xóa."""
    a, b = canonical_pair(customer_id, other_customer_id)
    res = await s.execute(
        text(
            "DELETE FROM customer_links "
            "WHERE tenant_id = :t AND customer_a_id = :a AND customer_b_id = :b"
        ),
        {"t": tenant_id, "a": a, "b": b},
    )
    if int(res.rowcount or 0) == 0:
        return False
    await record_signal(
        s,
        tenant_id,
        None,
        "customer_unlinked",
        {
            "customer_a_id": str(a),
            "customer_b_id": str(b),
            "actor_id": str(actor_id),
        },
    )
    return True


async def list_linked_customers(
    s: AsyncSession, *, tenant_id: UUID, customer_id: UUID
) -> list[LinkedCustomerRow]:
    """Liệt kê các khách liên kết trực tiếp (chỉ 1 bậc, không bắc cầu)."""
    rows = (
        await s.execute(
            text(
                "SELECT "
                "  CASE WHEN l.customer_a_id = :cid THEN l.customer_b_id ELSE l.customer_a_id END "
                "    AS linked_customer_id, "
                "  c.display_name, l.note, l.created_by, l.created_at "
                "FROM customer_links l "
                "JOIN customers c ON (c.tenant_id, c.id) = ( "
                "  l.tenant_id, "
                "  CASE WHEN l.customer_a_id = :cid THEN l.customer_b_id ELSE l.customer_a_id END "
                ") "
                "WHERE l.tenant_id = :t AND (l.customer_a_id = :cid OR l.customer_b_id = :cid) "
                "ORDER BY l.created_at DESC"
            ),
            {"t": tenant_id, "cid": customer_id},
        )
    ).all()
    return [
        LinkedCustomerRow(
            customer_id=r.linked_customer_id,
            display_name=r.display_name,
            note=r.note,
            created_by=r.created_by,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def delete_links_for_customer(s: AsyncSession, *, tenant_id: UUID, customer_id: UUID) -> int:
    """Xóa toàn bộ liên kết chéo kênh của khách (dùng khi xóa PII)."""
    res = await s.execute(
        text(
            "DELETE FROM customer_links "
            "WHERE tenant_id = :t AND (customer_a_id = :cid OR customer_b_id = :cid)"
        ),
        {"t": tenant_id, "cid": customer_id},
    )
    return int(res.rowcount or 0)
