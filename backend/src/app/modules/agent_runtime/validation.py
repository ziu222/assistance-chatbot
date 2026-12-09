"""Kiểm tra bản nháp bằng quy tắc xác định (bước 5; bất biến 4 và §7.4).

Lớp bảo vệ tin cậy nhất: không dựa vào lời tự đánh giá của model. Sai ⇒ `grounded=false`,
bản nháp vẫn được lưu để phân tích nhưng không bao giờ đủ điều kiện gửi.
"""

import re
from collections.abc import Iterable

from app.modules.agent_runtime.schemas import DraftOut, Source
from app.modules.orders.domain.order_flow import claims_order_placed
from app.shared.domain.currency import DEFAULT_CURRENCY
from app.shared.domain.text import extract_amounts, fold

MAX_REPLY = 1200
_HTML = re.compile(r"<\s*/?\s*[a-z!]", re.IGNORECASE)
_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"']+", re.IGNORECASE)
_URL_TAIL = ".,;:!?)]}…"  # dấu câu/ngoặc đóng ngay sau link
_QUESTIONS = re.compile(r"\?+")


def normalize_product_sources(
    sources: list[Source], products: Iterable[dict]
) -> tuple[list[Source], int]:
    """Chuẩn hóa nguồn `product` ghi tên/SKU về id khi khớp duy nhất trong kết quả tool.

    Nếu không khớp hoặc khớp nhiều sản phẩm khác nhau thì giữ nguyên để `validate_draft` chặn.
    Trả về `(danh sách nguồn sau chuẩn hóa, số nguồn đã chuẩn hóa)`.
    """
    valid_ids: set[str] = set()
    by_key: dict[str, set[str]] = {}
    for item in products:
        pid = str(item.get("id") or "").strip()
        if not pid:
            continue
        valid_ids.add(pid)
        for field in ("sku", "name"):
            raw = str(item.get(field) or "").strip()
            if raw:
                by_key.setdefault(fold(raw), set()).add(pid)

    normalized: list[Source] = []
    seen: set[tuple[str, str]] = set()
    rewritten = 0
    for src in sources:
        resolved = src
        if src.type == "product" and src.id not in valid_ids:
            matches = by_key.get(fold(src.id), set())
            if len(matches) == 1:
                resolved = Source(type="product", id=next(iter(matches)))
                rewritten += 1
        key = (resolved.type, resolved.id)
        if key not in seen:
            seen.add(key)
            normalized.append(resolved)
    return normalized, rewritten


def count_questions(reply: str) -> int:
    """Đếm số câu hỏi trong nháp (bỏ qua dấu `?` trong URL và gộp `??`)."""
    without_urls = _URL.sub("", reply)
    return len(_QUESTIONS.findall(without_urls))


def validate_draft(
    draft: DraftOut,
    *,
    valid_sources: set[tuple[str, str]],
    known_amounts: set[int],
    known_urls: frozenset[str] = frozenset(),
    currency: str = DEFAULT_CURRENCY,
    locale: str | None = None,
) -> list[str]:
    """Danh sách vấn đề (rỗng = hợp lệ).

    `known_amounts`: giá tool đã trả + số tiền trong FAQ/tài liệu.

    ponytail: tổng nhiều món không được chấp nhận (chỉ giá niêm yết); quá chặt còn hơn báo sai giá.
    """
    problems: list[str] = []
    if any((s.type, s.id) not in valid_sources for s in draft.sources):
        problems.append("source_not_provided")
    # Link chỉ hợp lệ khi đúng nguyên văn một link tool vừa trả hoặc chủ shop đã cấu hình (O4).
    urls = [u.rstrip(_URL_TAIL) for u in _URL.findall(draft.reply)]
    if _HTML.search(draft.reply) or any(u not in known_urls for u in urls):
        problems.append("url_or_html")
    if not 1 <= len(draft.reply.strip()) <= MAX_REPLY:
        problems.append("length")
    if not extract_amounts(draft.reply, currency=currency) <= known_amounts:
        problems.append("amount_mismatch")
    if claims_order_placed(draft.reply, locale=locale):  # chỉ nhân viên xác nhận đơn (ADR-0035)
        problems.append("order_claim")
    return problems
