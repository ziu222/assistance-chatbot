"""Chuẩn hóa văn bản và trích xuất số tiền đa tiền tệ (hàm thuần dùng chung giữa các module)."""

import unicodedata

from app.shared.domain.currency import DEFAULT_CURRENCY, extract_currency_amounts


def fold(value: str) -> str:
    """Chuẩn hóa để tìm kiếm: bỏ dấu tiếng Việt (kể cả đ), chữ thường, gộp khoảng trắng.

    Dùng cho cả dữ liệu lúc lưu và câu hỏi lúc tìm, nên "ao khoac" khớp "Áo khoác".
    """
    decomposed = unicodedata.normalize("NFD", value.replace("đ", "d").replace("Đ", "D"))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.lower().split())


def extract_amounts(text: str, *, currency: str = DEFAULT_CURRENCY) -> set[int]:
    """Các số tiền (đơn vị nhỏ nhất của `currency`) xuất hiện trong `text`.

    Mặc định `currency='VND'` giữ nguyên 100% hành vi hiện hữu. Số trần như "size 38" bị bỏ qua.
    """
    return extract_currency_amounts(text, currency)
