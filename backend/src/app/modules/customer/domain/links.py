"""Hàm thuần chuẩn hóa cặp khách hàng liên kết chéo kênh (không I/O)."""

from uuid import UUID

MAX_LINK_NOTE_LEN = 200


class SelfLinkError(ValueError):
    """Từ chối tự liên kết một khách hàng với chính mình."""


def canonical_pair(a: UUID, b: UUID) -> tuple[UUID, UUID]:
    """Trả cặp (nhỏ hơn, lớn hơn) khớp `CHECK (customer_a_id < customer_b_id)` trong Postgres."""
    if a == b:
        raise SelfLinkError("Cannot link a customer to themselves")
    return (a, b) if a < b else (b, a)


def normalize_link_note(note: str | None) -> str | None:
    if note is None:
        return None
    cleaned = note.strip()
    if not cleaned:
        return None
    if len(cleaned) > MAX_LINK_NOTE_LEN:
        raise ValueError(f"Link note exceeds {MAX_LINK_NOTE_LEN} characters")
    return cleaned
