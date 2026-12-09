"""FAQ đã duyệt và tài liệu nhỏ: CRUD theo tenant. Xóa = lưu trữ (nháp cũ còn trích nguồn tới)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.knowledge.domain.packs import (
    RenderedFaq,
    UnfilledPlaceholdersError,
    find_unfilled_placeholders,
)
from app.modules.knowledge.domain.text import fold

Kind = Literal["faq", "doc"]

# Tên bảng/cột cố định theo loại; không bao giờ lấy từ input.
_TABLES = {
    "faq": ("faq_entries", ("question", "answer")),
    "doc": ("knowledge_docs", ("title", "body")),
}


@dataclass(frozen=True)
class Entry:
    id: UUID
    first: str  # question | title
    second: str  # answer | body
    status: str
    created_at: datetime
    updated_at: datetime
    topics: list[str] | None = None  # None = hệ thống đoán; mảng = chủ shop đã chọn
    locale: str = "vi"


def _sql(kind: Kind) -> tuple[str, str, str]:
    table, (a, b) = _TABLES[kind]
    return table, a, b


async def list_entries(s: AsyncSession, kind: Kind, tenant_id: UUID) -> list[Entry]:
    table, a, b = _sql(kind)
    rows = await s.execute(
        text(
            f"SELECT id, {a}, {b}, status, created_at, updated_at, topics, locale FROM {table} "
            "WHERE tenant_id = :t ORDER BY created_at"
        ),
        {"t": tenant_id},
    )
    return [Entry(*r) for r in rows]


def _guard_approved_placeholders(first: str, second: str, status: str) -> None:
    if status != "approved":
        return
    unfilled = find_unfilled_placeholders(first, second)
    if unfilled:
        raise UnfilledPlaceholdersError(unfilled)


async def create_entry(
    s: AsyncSession,
    kind: Kind,
    tenant_id: UUID,
    first: str,
    second: str,
    status: str,
    topics: list[str] | None = None,
    locale: str = "vi",
) -> Entry:
    _guard_approved_placeholders(first, second, status)
    table, a, b = _sql(kind)
    row = (
        await s.execute(
            text(
                f"INSERT INTO {table} (id, tenant_id, {a}, {b}, status, topics, locale) "
                "VALUES (:id, :t, :x, :y, :st, :tp, :loc) "
                f"RETURNING id, {a}, {b}, status, created_at, updated_at, topics, locale"
            ),
            {
                "id": uuid4(),
                "t": tenant_id,
                "x": first,
                "y": second,
                "st": status,
                "tp": topics,
                "loc": locale,
            },
        )
    ).one()
    return Entry(*row)


async def update_entry(
    s: AsyncSession,
    kind: Kind,
    tenant_id: UUID,
    entry_id: UUID,
    *,
    first: str | None,
    second: str | None,
    status: str | None,
    topics: list[str] | None = None,
    set_topics: bool = False,  # True ⇒ ghi `topics` (kể cả None = quay lại để hệ thống đoán)
    locale: str | None = None,
) -> Entry | None:
    table, a, b = _sql(kind)
    existing = (
        await s.execute(
            text(f"SELECT {a}, {b}, status FROM {table} WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": entry_id},
        )
    ).first()
    if existing is None:
        return None
    _guard_approved_placeholders(
        existing[0] if first is None else first,
        existing[1] if second is None else second,
        existing[2] if status is None else status,
    )
    row = (
        await s.execute(
            text(
                f"UPDATE {table} SET {a} = COALESCE(CAST(:x AS text), {a}), "
                f"{b} = COALESCE(CAST(:y AS text), {b}), "
                "status = COALESCE(CAST(:st AS text), status), "
                "topics = CASE WHEN :set_tp THEN CAST(:tp AS text[]) ELSE topics END, "
                "locale = COALESCE(CAST(:loc AS text), locale), "
                "updated_at = now() "
                "WHERE tenant_id = :t AND id = :id "
                f"RETURNING id, {a}, {b}, status, created_at, updated_at, topics, locale"
            ),
            {
                "x": first,
                "y": second,
                "st": status,
                "t": tenant_id,
                "id": entry_id,
                "tp": topics,
                "set_tp": set_topics,
                "loc": locale,
            },
        )
    ).first()
    return Entry(*row) if row else None


async def apply_starter_pack_faqs(
    s: AsyncSession, tenant_id: UUID, faqs: Sequence[RenderedFaq]
) -> tuple[list[Entry], int]:
    """Tạo FAQ nháp từ gói mẫu cho `tenant_id`, chống trùng theo câu hỏi chuẩn hóa.

    Không tự phát hành: mọi mục đều ở trạng thái `draft` để chủ shop rà và duyệt.
    """
    existing = (
        await s.execute(
            text("SELECT question FROM faq_entries WHERE tenant_id = :t AND status <> 'archived'"),
            {"t": tenant_id},
        )
    ).scalars()
    seen = {fold(q) for q in existing}
    created: list[Entry] = []
    skipped = 0
    for faq in faqs:
        norm = fold(faq.question)
        if norm in seen:
            skipped += 1
            continue
        entry = await create_entry(
            s, "faq", tenant_id, faq.question, faq.answer, "draft", list(faq.topics)
        )
        seen.add(norm)
        created.append(entry)
    return created, skipped


async def list_knowledge_gaps(s: AsyncSession, tenant_id: UUID, days: int) -> list[tuple[str, int]]:
    """Đếm tín hiệu `knowledge_gap` theo chủ đề trong `days` ngày gần nhất."""
    rows = await s.execute(
        text(
            "SELECT COALESCE(t.topic, 'other') AS topic, count(*) AS n "
            "FROM learning_signals ls "
            "LEFT JOIN LATERAL jsonb_array_elements_text(ls.payload->'topics') AS t(topic) "
            "ON true "
            "WHERE ls.tenant_id = :t AND ls.kind = 'knowledge_gap' "
            "AND ls.created_at > now() - make_interval(days => :d) "
            "GROUP BY 1 ORDER BY n DESC, topic"
        ),
        {"t": tenant_id, "d": days},
    )
    return [(r.topic, r.n) for r in rows]
