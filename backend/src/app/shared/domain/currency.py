"""Đặc tả tiền tệ ISO-4217 theo đơn vị nguyên nhỏ nhất (`amount_minor`, ADR-0040): hàm thuần.

Không tự quy đổi tỉ giá. Mọi phép tính dùng `Decimal` để không sai số dấu phẩy động.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import MappingProxyType


@dataclass(frozen=True)
class CurrencySpec:
    code: str
    decimals: int
    symbol: str
    prefix_symbols: tuple[str, ...]
    suffix_units: tuple[str, ...]


DEFAULT_CURRENCY = "VND"

_SPECS: dict[str, CurrencySpec] = {
    "VND": CurrencySpec(
        code="VND",
        decimals=0,
        symbol="₫",
        prefix_symbols=("₫",),
        suffix_units=("vnd", "dong", "d", "₫"),
    ),
    "USD": CurrencySpec(
        code="USD",
        decimals=2,
        symbol="$",
        prefix_symbols=("us$", "usd", "$"),
        suffix_units=("usd", "dollar", "dollars"),
    ),
    "EUR": CurrencySpec(
        code="EUR",
        decimals=2,
        symbol="€",
        prefix_symbols=("eur", "€"),
        suffix_units=("eur", "euro", "euros", "€"),
    ),
    "SGD": CurrencySpec(
        code="SGD",
        decimals=2,
        symbol="S$",
        prefix_symbols=("s$", "sgd", "$"),
        suffix_units=("sgd", "dollar", "dollars"),
    ),
    "THB": CurrencySpec(
        code="THB",
        decimals=2,
        symbol="฿",
        prefix_symbols=("thb", "฿"),
        suffix_units=("thb", "baht", "บาท", "฿"),
    ),
    "JPY": CurrencySpec(
        code="JPY",
        decimals=0,
        symbol="¥",
        prefix_symbols=("jpy", "¥", "￥"),
        suffix_units=("jpy", "yen", "円"),
    ),
}

CURRENCY_SPECS: Mapping[str, CurrencySpec] = MappingProxyType(_SPECS)

# --- Biểu thức VND hiện hữu (giữ tương thích 100% với hành vi đã kiểm định) ---
_VND_AMOUNT = re.compile(
    r"(?<![\w.,])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*"
    r"(nghin|ngan|trieu|tr|k|vnd|dong|d)?(?![a-z0-9])"
)
_VND_THOUSANDS = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
_VND_MULTIPLIER: dict[str, int] = {
    "k": 1_000,
    "nghin": 1_000,
    "ngan": 1_000,
    "tr": 1_000_000,
    "trieu": 1_000_000,
}


def _fold_ascii(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.replace("đ", "d").replace("Đ", "D"))
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return " ".join(stripped.lower().split())


def normalize_currency(code: str | None) -> str:
    if not code:
        return DEFAULT_CURRENCY
    upper = code.strip().upper()
    if upper not in CURRENCY_SPECS:
        raise ValueError(f"Unsupported ISO-4217 currency: {code!r}")
    return upper


def get_currency_spec(code: str | None = None) -> CurrencySpec:
    return CURRENCY_SPECS[normalize_currency(code)]


def format_minor_amount(amount_minor: int, currency: str = DEFAULT_CURRENCY) -> str:
    """Định dạng số nguyên đơn vị nhỏ nhất để hiển thị (vd `2550, 'USD'` -> `'$25.50'`)."""
    spec = get_currency_spec(currency)
    sign = "-" if amount_minor < 0 else ""
    abs_minor = abs(amount_minor)
    if spec.decimals == 0:
        if spec.code == "VND":
            return f"{sign}{abs_minor:,}".replace(",", ".") + "₫"
        return f"{sign}{spec.symbol}{abs_minor:,}"
    scale = 10**spec.decimals
    major = Decimal(abs_minor) / Decimal(scale)
    formatted = f"{major:,.{spec.decimals}f}"
    return f"{sign}{spec.symbol}{formatted}"


def _extract_vnd(text: str) -> set[int]:
    found: set[int] = set()
    for number, unit in _VND_AMOUNT.findall(_fold_ascii(text)):
        thousands = bool(_VND_THOUSANDS.fullmatch(number))
        if not unit and not thousands:
            continue
        if thousands:
            raw_val = Decimal(re.sub(r"[.,]", "", number))
        else:
            raw_val = Decimal(number.replace(",", "."))
        mult = Decimal(_VND_MULTIPLIER.get(unit, 1))
        found.add(int((raw_val * mult).to_integral_value()))
    return found


def _parse_standard_number(raw: str, decimals: int) -> int | None:
    """Chuyển chuỗi số tiền có dấu ngàn/thập phân chuẩn sang đơn vị nguyên nhỏ nhất (`minor`)."""
    s = raw.strip()
    if not s:
        return None
    if decimals == 0:
        # Với JPY: '1,980' hoặc '1980' (không có phần xu)
        if "." in s and not re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
            return None
        digits = re.sub(r"[.,]", "", s)
        return int(digits) if digits.isdigit() else None

    # Hổ trợ cả kiểu Anh-Mỹ ('1,250.50') và kiểu Châu Âu cho EUR ('1.250,50' hoặc '19,99')
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            # Kiểu Châu Âu: '1.250,50'
            normalized = s.replace(".", "").replace(",", ".")
        else:
            # Kiểu Anh-Mỹ: '1,250.50'
            normalized = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            normalized = s.replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", s):
            normalized = s.replace(",", "")
        else:
            return None
    else:
        normalized = s

    try:
        dec = Decimal(normalized)
    except InvalidOperation:
        return None
    scale = Decimal(10**decimals)
    minor = dec * scale
    if minor != minor.to_integral_value():
        return None
    return int(minor)


def extract_currency_amounts(text: str, currency: str = DEFAULT_CURRENCY) -> set[int]:
    """Trích xuất tập số tiền theo đơn vị nhỏ nhất (`minor`) của `currency`.

    Bỏ qua các con số trần không kèm ký hiệu/đơn vị tiền (như `'size 38'`, `'7 days'`, `'2 items'`).
    """
    spec = get_currency_spec(currency)
    if spec.code == "VND":
        return _extract_vnd(text)

    lowered = text.lower()
    num_pat = r"(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{1,2})?"

    prefixes = "|".join(re.escape(p) for p in sorted(spec.prefix_symbols, key=len, reverse=True))
    suffixes = "|".join(re.escape(u) for u in sorted(spec.suffix_units, key=len, reverse=True))

    # Tiếng Nhật/Trung/Thái không có dấu cách giữa chữ và số ('価格は¥1,980（送料500円）'),
    # nên chỉ chặn chữ cái/chữ số Latin liền kề thay vì `\w` Unicode.
    prefix_rx = re.compile(rf"(?<![a-z0-9])(?:{prefixes})\s*({num_pat})(?![0-9])", re.IGNORECASE)
    suffix_rx = re.compile(rf"(?<![0-9.,])({num_pat})\s*(?:{suffixes})(?![a-z0-9])", re.IGNORECASE)

    found: set[int] = set()
    for rx in (prefix_rx, suffix_rx):
        for match in rx.finditer(lowered):
            parsed = _parse_standard_number(match.group(1), spec.decimals)
            if parsed is not None:
                found.add(parsed)
    return found
