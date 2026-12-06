"""Unit tests cho chuẩn hóa nguồn sản phẩm và đếm câu hỏi nháp thu đơn (E2.4)."""

from app.modules.agent_runtime.schemas import DraftOut, Source
from app.modules.agent_runtime.validation import (
    count_questions,
    normalize_product_sources,
    validate_draft,
)

PRODUCTS = [
    {"id": "prod-1", "sku": "AK-02", "name": "Áo khoác gió"},
    {"id": "prod-2", "sku": "QT-01", "name": "Quần tây ống suông"},
]


def test_normalize_product_sources_maps_unique_name_and_sku_to_id() -> None:
    sources = [
        Source(type="product", id="ao khoac gio"),
        Source(type="product", id="qt-01"),
        Source(type="faq", id="faq-1"),
    ]
    normalized, rewritten = normalize_product_sources(sources, PRODUCTS)
    assert rewritten == 2
    assert [(s.type, s.id) for s in normalized] == [
        ("product", "prod-1"),
        ("product", "prod-2"),
        ("faq", "faq-1"),
    ]


def test_normalize_product_sources_deduplicates_when_id_and_name_both_present() -> None:
    sources = [
        Source(type="product", id="prod-1"),
        Source(type="product", id="Áo khoác gió"),
    ]
    normalized, rewritten = normalize_product_sources(sources, PRODUCTS)
    assert rewritten == 1
    assert [(s.type, s.id) for s in normalized] == [("product", "prod-1")]


def test_normalize_product_sources_keeps_ambiguous_or_unknown_names() -> None:
    ambiguous = [
        {"id": "prod-a", "sku": "AK-01", "name": "Áo thun cơ bản"},
        {"id": "prod-b", "sku": "AK-02", "name": "Áo thun cơ bản"},
    ]
    sources = [
        Source(type="product", id="Áo thun cơ bản"),
        Source(type="product", id="Không tồn tại"),
    ]
    normalized, rewritten = normalize_product_sources(sources, ambiguous)
    assert rewritten == 0
    assert [(s.type, s.id) for s in normalized] == [
        ("product", "Áo thun cơ bản"),
        ("product", "Không tồn tại"),
    ]

    draft = DraftOut(
        reply="Dạ áo thun cơ bản còn hàng ạ.",
        sources=normalized,
        needs_human=False,
        reason="",
    )
    problems = validate_draft(
        draft,
        valid_sources={("product", "prod-a"), ("product", "prod-b")},
        known_amounts=set(),
    )
    assert problems == ["source_not_provided"]


def test_validate_draft_passes_after_unique_product_source_normalization() -> None:
    raw = DraftOut(
        reply="Dạ áo khoác gió giá 350.000đ ạ.",
        sources=[Source(type="product", id="Áo khoác gió")],
        needs_human=False,
        reason="",
    )
    normalized, rewritten = normalize_product_sources(raw.sources, PRODUCTS)
    assert rewritten == 1
    draft = raw.model_copy(update={"sources": normalized})
    assert (
        validate_draft(
            draft,
            valid_sources={("product", "prod-1")},
            known_amounts={350_000},
        )
        == []
    )


def test_count_questions_handles_single_multiple_repeated_and_url_query() -> None:
    assert count_questions("Dạ shop đã ghi nhận thông tin ạ.") == 0
    assert count_questions("Anh/chị muốn lấy mấy cái ạ?") == 1
    assert count_questions("Anh/chị lấy mấy cái ạ? Cho em xin SĐT và địa chỉ nhé?") == 2
    assert count_questions("Anh/chị lấy size nào ạ??") == 1
    assert (
        count_questions("Anh/chị xem tại https://shop.vn/ao?size=M&color=den rồi báo em nhé?") == 1
    )
