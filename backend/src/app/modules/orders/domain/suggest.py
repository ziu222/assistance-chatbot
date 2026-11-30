"""Gợi ý `OrderFlowConfig` từ FAQ/tài liệu đã duyệt (thiết kế 03 §4.3): hàm thuần.

Chỉ là bản nháp: chủ shop sửa rồi tự phát hành. Câu hướng dẫn thanh toán chép NGUYÊN VĂN từ tri
thức của shop, không nhờ model viết lại, vì trong đó có số tài khoản (thiết kế 03 §3.4).

ponytail: chỉ điền phần thanh toán bằng từ khóa. §4.3 giao việc này cho trợ lý viết (2.11); thêm
LLM khi chủ shop cần điền cả mục khác (phí ship, cách đặt hàng) từ văn bản tự do.
"""

import re
from dataclasses import dataclass

from app.modules.knowledge.domain.releases import KnowledgeSnapshot, SnapshotItem
from app.modules.knowledge.domain.text import fold
from app.modules.orders.domain.order_flow import OrderFlowConfig

# Đã fold. `cod` phải đứng riêng một từ để không dính vào chữ khác.
_COD = re.compile(r"\bcod\b|thanh toan khi nhan|thu ho")
_BANK = re.compile(r"chuyen khoan|\bstk\b|so tai khoan")
MAX_PAYMENT_TEXT = 1000  # = max_length của OrderFlowConfig.payment_text


@dataclass(frozen=True)
class OrderFlowSuggestion:
    config: OrderFlowConfig
    filled: tuple[str, ...]  # các trường đã điền, để màn hình nhắc chủ shop kiểm tra
    sources: tuple[tuple[str, str], ...]  # ("faq" | "doc", id) đã dựa vào


def _methods(item: SnapshotItem) -> list[str]:
    text = fold(f"{item.first} {item.second}")
    return [m for m, rx in (("cod", _COD), ("bank_transfer", _BANK)) if rx.search(text)]


def suggest_order_flow(snapshot: KnowledgeSnapshot, base: OrderFlowConfig) -> OrderFlowSuggestion:
    """Điền `payment_methods` và `payment_text` lên `base`; các trường khác giữ nguyên."""
    found: list[tuple[str, SnapshotItem, list[str]]] = []
    for kind, items in (("faq", snapshot.faqs), ("doc", snapshot.docs)):
        for e in items:
            stored = list(e.topics) if e.topics is not None else None
            methods = _methods(e)
            # Chủ shop đã gắn chủ đề khác thanh toán thì tôn trọng; chưa gắn thì xét theo chữ.
            if methods and (stored is None or "payment" in stored):
                found.append((kind, e, methods))
    if not found:
        return OrderFlowSuggestion(config=base, filled=(), sources=())

    methods = [m for m in ("cod", "bank_transfer") if any(m in f[2] for f in found)]
    # Đoạn có chuyển khoản trước (chứa STK, phải nguyên văn), rồi FAQ trước tài liệu.
    fits = [f for f in found if len(f[1].second.strip()) <= MAX_PAYMENT_TEXT]
    fits.sort(key=lambda f: ("bank_transfer" not in f[2], f[0] != "faq"))
    update: dict = {"payment_methods": methods}
    sources = {(kind, e.id) for kind, e, _ in found}
    if fits:
        update["payment_text"] = fits[0][1].second.strip()
    config = OrderFlowConfig.model_validate(base.model_dump() | update)
    return OrderFlowSuggestion(config=config, filled=tuple(update), sources=tuple(sorted(sources)))
