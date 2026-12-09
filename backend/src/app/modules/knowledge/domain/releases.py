"""Ảnh chụp bản phát hành tri thức và dựng khối `<knowledge>` xác định (thiết kế 05 L2): hàm thuần.

Cùng ảnh chụp ⇒ cùng khối `<knowledge>` và cùng `knowledge_hash` (ADR-0038).
"""

import hashlib
from collections.abc import Iterable
from dataclasses import dataclass
from html import escape
from typing import Any, Literal

from app.modules.knowledge.domain.topics import covered, effective_topics, missing_line

ReleaseReason = Literal["manual_edit", "lesson"]


@dataclass(frozen=True)
class SnapshotItem:
    id: str
    first: str  # question | title
    second: str  # answer | body
    topics: tuple[str, ...] | None = None
    locale: str = "vi"

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "first": self.first,
            "second": self.second,
            "topics": list(self.topics) if self.topics is not None else None,
        }
        if self.locale != "vi":
            out["locale"] = self.locale
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SnapshotItem":
        raw_topics = data.get("topics")
        return cls(
            id=str(data["id"]),
            first=str(data["first"]),
            second=str(data["second"]),
            topics=tuple(raw_topics) if raw_topics is not None else None,
            locale=str(data.get("locale") or "vi"),
        )


@dataclass(frozen=True)
class KnowledgeSnapshot:
    faqs: tuple[SnapshotItem, ...]
    docs: tuple[SnapshotItem, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "faqs": [e.as_dict() for e in self.faqs],
            "docs": [e.as_dict() for e in self.docs],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KnowledgeSnapshot":
        faqs = sorted((SnapshotItem.from_dict(x) for x in data.get("faqs", ())), key=lambda e: e.id)
        docs = sorted((SnapshotItem.from_dict(x) for x in data.get("docs", ())), key=lambda e: e.id)
        return cls(faqs=tuple(faqs), docs=tuple(docs))


def entry_hash(item: SnapshotItem) -> str:
    """Vân tay nội dung một mục: ca hồi quy chỉ còn hiệu lực khi mục còn đúng vân tay này."""
    return hashlib.sha256("\n".join((item.first, item.second)).encode()).hexdigest()[:16]


def find_item(snapshot: "KnowledgeSnapshot", item_id: str) -> SnapshotItem | None:
    return next((e for e in (*snapshot.faqs, *snapshot.docs) if e.id == item_id), None)


@dataclass(frozen=True)
class RenderedKnowledge:
    block: str
    hash: str
    sources: frozenset[tuple[str, str]]
    text: str


def build_snapshot(faqs: Iterable[SnapshotItem], docs: Iterable[SnapshotItem]) -> KnowledgeSnapshot:
    """Sắp xếp cố định theo ID để ảnh chụp và `knowledge_hash` hoàn toàn xác định."""
    return KnowledgeSnapshot(
        faqs=tuple(sorted(faqs, key=lambda e: e.id)),
        docs=tuple(sorted(docs, key=lambda e: e.id)),
    )


def filter_snapshot_by_locale(
    snapshot: KnowledgeSnapshot,
    locale: str,
    *,
    fallback_locale: str | None = None,
) -> KnowledgeSnapshot:
    """Lọc ảnh chụp theo `locale`; nếu rỗng và có `fallback_locale` thì rơi về `fallback_locale`."""
    faqs = tuple(e for e in snapshot.faqs if e.locale == locale)
    docs = tuple(e for e in snapshot.docs if e.locale == locale)
    if (faqs or docs) or not fallback_locale or fallback_locale == locale:
        return KnowledgeSnapshot(faqs=faqs, docs=docs)
    return KnowledgeSnapshot(
        faqs=tuple(e for e in snapshot.faqs if e.locale == fallback_locale),
        docs=tuple(e for e in snapshot.docs if e.locale == fallback_locale),
    )


def render_knowledge(
    snapshot: KnowledgeSnapshot, *, default_locale: str = "vi"
) -> RenderedKnowledge:
    """Dựng khối `<knowledge>` và `knowledge_hash` xác định (giữ 1 prefix cache/release, ADR-0028).

    Khi mọi mục đều thuộc `default_locale`, định dạng giữ nguyên 100% tương thích ngược.
    Khi có mục đa ngôn ngữ, nhóm `default_locale` lên trước rồi các locale khác theo `(locale, id)`
    và gắn thuộc tính `locale="..."` trên mục khác `default_locale`.
    """
    entries = [*snapshot.faqs, *snapshot.docs]
    multi_locale = any(e.locale != default_locale for e in entries)

    def _order(items: tuple[SnapshotItem, ...]) -> list[SnapshotItem]:
        if not multi_locale:
            return list(items)
        return sorted(items, key=lambda e: (0 if e.locale == default_locale else 1, e.locale, e.id))

    def _loc_attr(e: SnapshotItem) -> str:
        return (
            f' locale="{escape(e.locale)}"' if multi_locale and e.locale != default_locale else ""
        )

    faqs_ordered = _order(snapshot.faqs)
    docs_ordered = _order(snapshot.docs)
    parts = [
        f'<faq id="{e.id}"{_loc_attr(e)}>\nQ: {e.first}\nA: {e.second}\n</faq>'
        for e in faqs_ordered
    ]
    parts += [
        f'<doc id="{e.id}" title="{escape(e.first)}"{_loc_attr(e)}>\n{e.second}\n</doc>'
        for e in docs_ordered
    ]
    gap = missing_line(
        covered(
            effective_topics(
                list(e.topics) if e.topics is not None else None, f"{e.first} {e.second}"
            )
            for e in entries
        )
    )
    if gap:
        parts.append(f"<missing>{gap}</missing>")
    block = "<knowledge>\n" + "\n".join(parts) + "\n</knowledge>"
    return RenderedKnowledge(
        block=block,
        hash=hashlib.sha256(block.encode()).hexdigest(),
        sources=frozenset(
            [("faq", e.id) for e in snapshot.faqs] + [("doc", e.id) for e in snapshot.docs]
        ),
        text="\n".join(f"{e.first} {e.second}" for e in entries),
    )
