"""Quy tắc nghiệp vụ thuần cho OMS Lite (Phase B4): state machine, snapshot giá/nguồn, chuyển hướng.

Hàm thuần, không I/O, không phụ thuộc DB/HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from app.modules.knowledge.domain.catalog_csv import parse_url
from app.shared.domain.currency import DEFAULT_CURRENCY, normalize_currency

OrderStatus = Literal[
    "collecting",
    "ready",
    "confirmed",
    "redirected_external",
    "cancelled",
    "expired",
]
PaymentMethod = Literal["cod", "bank_transfer", "external"]
OrderActionKind = Literal["edited", "confirmed", "redirected_external", "cancelled"]

OPEN_ORDER_STATUSES: frozenset[str] = frozenset({"collecting", "ready"})
TERMINAL_ORDER_STATUSES: frozenset[str] = frozenset(
    {"confirmed", "redirected_external", "cancelled", "expired"}
)
EXTERNAL_DESTINATIONS: frozenset[str] = frozenset(
    {"marketplace_link", "product_link", "website_checkout"}
)
STALE_CATALOG_THRESHOLD = timedelta(hours=24)


class OmsDomainError(ValueError):
    """Lỗi vi phạm quy tắc nghiệp vụ OMS ở tầng Domain."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        kind: Literal["rule", "conflict", "not_found"] = "rule",
        details: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.kind = kind
        self.details = details


@dataclass(frozen=True)
class CatalogItemMeta:
    """Siêu dữ liệu hiện hành của sản phẩm trong catalog (dùng để khóa snapshot khi chốt đơn)."""

    source: str
    external_id: str | None
    synced_at: datetime | None
    active: bool
    current_price_minor: int | None = None


@dataclass(frozen=True)
class FrozenOrderItem:
    catalog_item_id: str | None
    sku: str
    name: str
    variant: str | None
    quantity: int
    unit_price_minor: int
    catalog_source: str | None
    external_id: str | None
    catalog_synced_at: str | None
    stale_at_confirm: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "catalog_item_id": self.catalog_item_id,
            "sku": self.sku,
            "name": self.name,
            "variant": self.variant,
            "quantity": self.quantity,
            "unit_price_minor": self.unit_price_minor,
            "catalog_source": self.catalog_source,
            "external_id": self.external_id,
            "catalog_synced_at": self.catalog_synced_at,
            "stale_at_confirm": self.stale_at_confirm,
        }


@dataclass(frozen=True)
class OrderPriceSnapshot:
    currency: str
    subtotal_minor: int
    frozen_at: str
    payment_method: str | None
    destination: str
    external_url: str | None
    has_stale_item: bool
    items: tuple[FrozenOrderItem, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "currency": self.currency,
            "subtotal_minor": self.subtotal_minor,
            "frozen_at": self.frozen_at,
            "payment_method": self.payment_method,
            "destination": self.destination,
            "external_url": self.external_url,
            "has_stale_item": self.has_stale_item,
            "items": [i.to_dict() for i in self.items],
        }


def is_item_stale(meta: CatalogItemMeta | None, now: datetime) -> bool:
    """Sản phẩm bị ẩn/xóa hoặc từ nguồn ngoài chưa sync > 24h thì xem là stale."""
    if meta is None:
        return False
    if not meta.active:
        return True
    if meta.source in ("csv", "manual") or meta.synced_at is None:
        return False
    return (now - meta.synced_at) > STALE_CATALOG_THRESHOLD


def assert_mutable_order(
    *,
    current_status: str,
    current_version: int,
    expected_version: int | None,
) -> None:
    """Đảm bảo phiếu còn mở và khớp version lạc quan nếu client gửi lên."""
    if current_status not in OPEN_ORDER_STATUSES:
        raise OmsDomainError(
            "order_already_closed",
            "Phiếu đặt hàng đã được xử lý hoặc hết hạn; vui lòng tải lại.",
            kind="conflict",
        )
    if expected_version is not None and expected_version != current_version:
        raise OmsDomainError(
            "version_conflict",
            "Phiếu đặt hàng vừa được người khác cập nhật; vui lòng tải lại.",
            kind="conflict",
        )


def build_price_snapshot(
    *,
    items: list[dict[str, Any]],
    catalog_meta_by_id: dict[str, CatalogItemMeta],
    currency: str | None,
    destination: str,
    payment_method: PaymentMethod | None,
    external_url: str | None,
    now: datetime,
) -> OrderPriceSnapshot:
    """Đóng băng giá, đơn vị tiền tệ và nguồn gốc sản phẩm tại thời điểm chốt/chuyển hướng."""
    norm_currency = normalize_currency(currency or DEFAULT_CURRENCY)
    frozen_items: list[FrozenOrderItem] = []
    subtotal_minor = 0
    has_stale = False

    for raw in items:
        item_id = str(raw.get("catalog_item_id") or "").strip() or None
        meta = catalog_meta_by_id.get(item_id) if item_id else None
        qty = max(int(raw.get("quantity") or 0), 1)
        unit_price = int(raw.get("unit_price_vnd") or 0)
        if unit_price < 0:
            raise OmsDomainError("invalid_item_price", "Đơn giá sản phẩm không hợp lệ.")
        stale = is_item_stale(meta, now)
        if stale:
            has_stale = True
        subtotal_minor += unit_price * qty
        frozen_items.append(
            FrozenOrderItem(
                catalog_item_id=item_id,
                sku=str(raw.get("sku") or ""),
                name=str(raw.get("name") or ""),
                variant=raw.get("variant"),
                quantity=qty,
                unit_price_minor=unit_price,
                catalog_source=meta.source if meta else raw.get("catalog_source"),
                external_id=meta.external_id if meta else raw.get("external_id"),
                catalog_synced_at=(meta.synced_at.isoformat() if meta and meta.synced_at else None),
                stale_at_confirm=stale,
            )
        )

    return OrderPriceSnapshot(
        currency=norm_currency,
        subtotal_minor=subtotal_minor,
        frozen_at=now.isoformat(),
        payment_method=payment_method,
        destination=destination,
        external_url=external_url,
        has_stale_item=has_stale,
        items=tuple(frozen_items),
    )


def evaluate_confirm(
    *,
    current_status: str,
    current_version: int,
    expected_version: int | None,
    destination: str,
    items: list[dict[str, Any]],
    catalog_meta_by_id: dict[str, CatalogItemMeta],
    currency: str | None,
    payment_method: Literal["cod", "bank_transfer"] | None,
    allowed_payment_methods: list[str] | tuple[str, ...],
    allow_stale: bool,
    now: datetime,
) -> OrderPriceSnapshot:
    """Kiểm tra điều kiện xác nhận đơn trực tiếp và tạo snapshot bất biến."""
    assert_mutable_order(
        current_status=current_status,
        current_version=current_version,
        expected_version=expected_version,
    )
    if destination == "marketplace_link":
        raise OmsDomainError(
            "use_external_redirect",
            "Đơn này thuộc luồng gửi link sàn; hãy dùng thao tác chuyển hướng sàn.",
            kind="rule",
        )
    chosen_payment = payment_method or (
        allowed_payment_methods[0] if allowed_payment_methods else "cod"
    )
    if allowed_payment_methods and chosen_payment not in allowed_payment_methods:
        raise OmsDomainError(
            "invalid_payment_method",
            "Phương thức thanh toán không nằm trong cấu hình quy trình đơn.",
            kind="rule",
            details=[str(chosen_payment)],
        )
    snapshot = build_price_snapshot(
        items=items,
        catalog_meta_by_id=catalog_meta_by_id,
        currency=currency,
        destination=destination,
        payment_method=chosen_payment,  # type: ignore[arg-type]
        external_url=None,
        now=now,
    )
    if snapshot.has_stale_item and not allow_stale:
        raise OmsDomainError(
            "catalog_item_stale_or_inactive",
            "Sản phẩm từ nguồn ngoài đã quá hạn đồng bộ hoặc ngừng bán; hãy kiểm tra lại giá.",
            kind="rule",
        )
    return snapshot


def evaluate_redirect(
    *,
    current_status: str,
    current_version: int,
    expected_version: int | None,
    destination: str,
    external_url: str | None,
    items: list[dict[str, Any]],
    catalog_meta_by_id: dict[str, CatalogItemMeta],
    currency: str | None,
    now: datetime,
) -> tuple[str, OrderPriceSnapshot]:
    """Kiểm tra điều kiện đóng đơn dạng điều hướng ra sàn/website ngoài."""
    assert_mutable_order(
        current_status=current_status,
        current_version=current_version,
        expected_version=expected_version,
    )
    if destination not in EXTERNAL_DESTINATIONS:
        raise OmsDomainError(
            "redirect_not_applicable",
            "Quy trình đơn hiện tại không phải luồng chuyển hướng link ngoài.",
            kind="rule",
        )
    raw_url = (external_url or "").strip() or next(
        (str(i.get("url") or "").strip() for i in items if i.get("url")), ""
    )
    try:
        validated_url = parse_url(raw_url)
    except ValueError as exc:
        raise OmsDomainError("invalid_external_url", str(exc), kind="rule") from exc
    if not validated_url:
        raise OmsDomainError(
            "missing_external_url",
            "Cần cung cấp link sản phẩm/sàn hợp lệ trước khi chuyển hướng đơn.",
            kind="rule",
        )
    snapshot = build_price_snapshot(
        items=items,
        catalog_meta_by_id=catalog_meta_by_id,
        currency=currency,
        destination=destination,
        payment_method="external",
        external_url=validated_url,
        now=now,
    )
    return validated_url, snapshot
