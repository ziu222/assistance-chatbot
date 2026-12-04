"""Unit tests cho hàm thuần chuẩn hóa cặp liên kết khách hàng."""

from uuid import UUID

import pytest

from app.modules.customer.domain.links import (
    MAX_LINK_NOTE_LEN,
    SelfLinkError,
    canonical_pair,
    normalize_link_note,
)


def test_canonical_pair_is_symmetric_and_ordered():
    a = UUID("00000000-0000-0000-0000-000000000001")
    b = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")

    assert canonical_pair(a, b) == (a, b)
    assert canonical_pair(b, a) == (a, b)


def test_canonical_pair_rejects_self_link():
    cid = UUID("11111111-1111-1111-1111-111111111111")
    with pytest.raises(SelfLinkError):
        canonical_pair(cid, cid)


def test_normalize_link_note():
    assert normalize_link_note(None) is None
    assert normalize_link_note("   ") is None
    assert normalize_link_note("  Cùng số điện thoại  ") == "Cùng số điện thoại"
    with pytest.raises(ValueError):
        normalize_link_note("a" * (MAX_LINK_NOTE_LEN + 1))
