"""Parse CSV/Sheets catalog (một dòng mỗi biến thể) thành sản phẩm theo SKU; báo lỗi kèm số dòng."""

import csv
import io
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from app.modules.knowledge.domain.text import fold

REQUIRED = ("sku", "name", "price_vnd")
# Các cột tùy chọn: `description`, `size`, `color`, `stock` (mặc định 0), `url` (thiết kế 03 O4).
MAX_URL = 500
MAX_ROWS = 5000
MAX_ERRORS = 20

_DELIMITERS = (",", ";", "\t")
_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "sku": ("sku", "ma", "ma sp", "ma san pham", "ma hang", "code", "product code"),
    "name": (
        "name",
        "ten",
        "ten sp",
        "ten san pham",
        "ten hang",
        "san pham",
        "product",
        "product name",
    ),
    "price_vnd": (
        "price vnd",
        "price",
        "gia",
        "gia ban",
        "gia vnd",
        "gia ban vnd",
        "don gia",
        "gia niem yet",
        "gia sp",
    ),
    "description": ("description", "desc", "mo ta", "mo ta sp", "mo ta san pham", "ghi chu"),
    "size": ("size", "kich co", "kich thuoc", "co"),
    "color": ("color", "colour", "mau", "mau sac"),
    "stock": (
        "stock",
        "ton",
        "ton kho",
        "so luong",
        "sl",
        "so luong ton",
        "kho",
        "qty",
        "quantity",
    ),
    "url": ("url", "link", "link sp", "link san pham", "duong dan", "website"),
}
_ALIAS_TO_CANONICAL: dict[str, str] = {
    alias: canonical for canonical, aliases in _HEADER_ALIASES.items() for alias in aliases
}
_SEP_RE = re.compile(r"[_/\-]+")
_PAREN_RE = re.compile(r"\([^)]*\)")
_SHEET_ERROR_RE = re.compile(r"^#[A-Z0-9/!?]+$", re.IGNORECASE)
_CURRENCY_SUFFIX_RE = re.compile(r"[\s\u00a0]*(?:vn[dđ]|đồng|dong|[₫đd])$", re.IGNORECASE)
_PLAIN_INT_RE = re.compile(r"^\d+$")
_DOT_THOUSANDS_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_COMMA_THOUSANDS_RE = re.compile(r"^\d{1,3}(?:,\d{3})+$")


class CatalogCsvError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class ParsedItem:
    sku: str
    name: str
    description: str | None
    price_vnd: int
    variants: list[dict] = field(default_factory=list)
    url: str | None = None


def _canonical_header(raw: str) -> str | None:
    """Ánh xạ tiêu đề cột (Anh/Việt, không phân biệt hoa thường/dấu) về tên chuẩn."""
    folded = fold(_SEP_RE.sub(" ", raw))
    if folded in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[folded]
    without_parens = fold(_SEP_RE.sub(" ", _PAREN_RE.sub(" ", raw)))
    return _ALIAS_TO_CANONICAL.get(without_parens)


def _detect_delimiter(text: str) -> str:
    """Tự nhận dấu phân cách (`,`, `;`, tab) dựa trên dòng tiêu đề đầu tiên không rỗng."""
    header_line = next((line for line in text.splitlines() if line.strip()), "")
    if not header_line:
        return ","

    def score(delim: str) -> tuple[int, int]:
        cols = next(csv.reader([header_line], delimiter=delim), [])
        matched = sum(1 for c in cols if _canonical_header(c) is not None)
        return (matched, len(cols))

    return max(_DELIMITERS, key=score)


def parse_url(value: str | None) -> str | None:
    """Chỉ nhận link https có tên miền, không khoảng trắng. Rỗng ⇒ None; sai ⇒ ValueError."""
    value = (value or "").strip()
    if not value:
        return None
    parts = urlsplit(value)
    if (
        parts.scheme != "https"
        or not parts.netloc
        or len(value) > MAX_URL
        or any(c.isspace() for c in value)
    ):
        raise ValueError("url must be a full https link")
    return value


def _is_sheet_error(value: str) -> bool:
    return bool(_SHEET_ERROR_RE.fullmatch(value))


def parse_price_vnd(value: str) -> int:
    """Chuẩn hóa giá VND (`250.000`, `250,000đ`, `250.000 ₫`) về số nguyên không âm.

    Chỉ bỏ dấu `.` hoặc `,` khi là phân nhóm ngàn (đúng 3 chữ số sau dấu); từ chối số thập phân
    như `250.5` hoặc lỗi công thức Excel/Sheets (`#N/A`, `#REF!`).
    """
    raw = value.strip()
    if not raw:
        raise ValueError("price_vnd must be a whole number")
    if _is_sheet_error(raw):
        raise ValueError(f"price_vnd has spreadsheet error ({raw})")
    cleaned = _CURRENCY_SUFFIX_RE.sub("", raw).strip().strip("\u00a0")
    if cleaned.startswith("-"):
        rest = cleaned[1:].strip()
        if (
            _PLAIN_INT_RE.fullmatch(rest)
            or _DOT_THOUSANDS_RE.fullmatch(rest)
            or _COMMA_THOUSANDS_RE.fullmatch(rest)
        ):
            raise ValueError("price_vnd must be >= 0")
        raise ValueError("price_vnd must be a whole number")
    if _PLAIN_INT_RE.fullmatch(cleaned):
        return int(cleaned)
    if _DOT_THOUSANDS_RE.fullmatch(cleaned):
        return int(cleaned.replace(".", ""))
    if _COMMA_THOUSANDS_RE.fullmatch(cleaned):
        return int(cleaned.replace(",", ""))
    raise ValueError("price_vnd must be a whole number")


def _int(value: str, column: str, line: int, errors: list[str]) -> int | None:
    raw = value.strip()
    if _is_sheet_error(raw):
        errors.append(f"line {line}: {column} has spreadsheet error ({raw})")
        return None
    try:
        number = int(raw)
    except ValueError:
        errors.append(f"line {line}: {column} must be a whole number")
        return None
    if number < 0:
        errors.append(f"line {line}: {column} must be >= 0")
        return None
    return number


def _price(value: str, line: int, errors: list[str]) -> int | None:
    try:
        return parse_price_vnd(value)
    except ValueError as exc:
        errors.append(f"line {line}: {exc}")
        return None


def parse_catalog_csv(content: str) -> list[ParsedItem]:
    clean = content.removeprefix("\ufeff")
    delimiter = _detect_delimiter(clean)
    reader = csv.DictReader(io.StringIO(clean), delimiter=delimiter)
    return parse_catalog_records(reader.fieldnames, reader)


def parse_catalog_table(values: Sequence[Sequence[str]]) -> list[ParsedItem]:
    """Bảng như Google Sheets trả: dòng đầu là header, ô trống cuối dòng có thể bị lược."""
    if not values:
        raise CatalogCsvError(["no data rows"])
    header = [str(h).strip() for h in values[0]]
    records = (
        {h: str(row[i]) if i < len(row) else "" for i, h in enumerate(header)} for row in values[1:]
    )
    return parse_catalog_records(header, records)


def _map_headers(fieldnames: Sequence[str] | None) -> dict[str, str]:
    """Trả map `tên_chuẩn -> tên_cột_gốc`; báo lỗi nếu trùng cột chuẩn hoặc thiếu cột bắt buộc."""
    mapping: dict[str, str] = {}
    duplicates: list[str] = []
    for raw in fieldnames or []:
        if raw is None:
            continue
        canonical = _canonical_header(raw)
        if canonical is None:
            continue
        if canonical in mapping:
            duplicates.append(canonical)
        else:
            mapping[canonical] = raw
    if duplicates:
        raise CatalogCsvError([f"duplicate columns: {', '.join(dict.fromkeys(duplicates))}"])
    missing = [c for c in REQUIRED if c not in mapping]
    if missing:
        raise CatalogCsvError([f"missing columns: {', '.join(missing)}"])
    return mapping


def parse_catalog_records(
    fieldnames: Sequence[str] | None, records: Iterable[dict[str, str | None]]
) -> list[ParsedItem]:
    cols = _map_headers(fieldnames)

    def cell(row: dict[str, str | None], canonical: str) -> str:
        raw_key = cols.get(canonical)
        if raw_key is None:
            return ""
        return (row.get(raw_key) or "").strip()

    items: dict[str, ParsedItem] = {}
    errors: list[str] = []
    rows = 0
    for line, row in enumerate(records, start=2):  # dòng 1 là header
        if all(not (v or "").strip() for k, v in row.items() if k is not None):
            continue
        rows += 1
        if rows > MAX_ROWS:
            raise CatalogCsvError([f"too many rows (max {MAX_ROWS})"])
        sku, name = cell(row, "sku"), cell(row, "name")
        if not sku:
            errors.append(f"line {line}: sku is required")
        if not name:
            errors.append(f"line {line}: name is required")
        price = _price(cell(row, "price_vnd"), line, errors)
        raw_stock = cell(row, "stock")
        stock = 0 if not raw_stock else _int(raw_stock, "stock", line, errors)
        if not sku or not name or price is None or stock is None:
            continue

        description = cell(row, "description") or None
        try:
            url = parse_url(cell(row, "url"))
        except ValueError as exc:
            errors.append(f"line {line}: {exc}")
            continue
        item = items.get(sku)
        if item is None:
            item = items[sku] = ParsedItem(sku, name, description, price, url=url)
        elif url and item.url and url != item.url:
            errors.append(f"line {line}: sku {sku} has a different url than before")
            continue
        elif (item.name, item.price_vnd) != (name, price):
            errors.append(f"line {line}: sku {sku} has a different name or price than before")
            continue
        variant = {
            "size": cell(row, "size") or None,
            "color": cell(row, "color") or None,
            "stock": stock,
        }
        if any(
            (v["size"], v["color"]) == (variant["size"], variant["color"]) for v in item.variants
        ):
            errors.append(f"line {line}: duplicate variant for sku {sku}")
            continue
        item.variants.append(variant)

    if errors:
        raise CatalogCsvError(errors[:MAX_ERRORS])
    if not items:
        raise CatalogCsvError(["no data rows"])
    return list(items.values())
