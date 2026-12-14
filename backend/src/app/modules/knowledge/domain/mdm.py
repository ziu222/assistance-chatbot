"""Quy tắc nghiệp vụ thuần cho Knowledge MDM (Phase B5): quyền sở hữu nguồn & sức khỏe đồng bộ.

Hàm thuần, không I/O, không phụ thuộc DB/HTTP.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

SourceKind = Literal["csv", "sheets", "shopee", "tiktok"]
ExternalSourceKind = Literal["sheets", "shopee", "tiktok"]
HealthStatus = Literal[
    "not_configured",
    "healthy",
    "stale",
    "auth_expired",
    "rate_limited",
    "misconfigured",
]

MANAGED_SOURCES: frozenset[str] = frozenset({"sheets", "shopee", "tiktok"})
STALE_AFTER = timedelta(hours=24)
TOKEN_REFRESH_BUFFER = timedelta(minutes=15)


class MdmDomainError(ValueError):
    """Lỗi vi phạm quy tắc MDM ở tầng Domain."""

    def __init__(self, code: str, message: str, *, details: list[str] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


def assert_manual_editable(source: str) -> None:
    """Bất biến MDM: 1 nguồn sở hữu mỗi SKU; item đồng bộ từ nguồn ngoài không được sửa tay."""
    if source in MANAGED_SOURCES:
        label = {"sheets": "Google Sheets", "shopee": "Shopee", "tiktok": "TikTok Shop"}.get(
            source, source
        )
        raise MdmDomainError(
            "source_managed_item",
            f"Sản phẩm này được đồng bộ tự động từ {label}; vui lòng chỉnh sửa tại nguồn gốc.",
            details=[source],
        )


@dataclass(frozen=True)
class CatalogSourceHealth:
    source: str
    status: HealthStatus
    reason: str | None
    last_synced_at: datetime | None
    stale: bool


def evaluate_source_health(
    *,
    source: str,
    configured: bool,
    has_credentials: bool,
    last_run_status: str | None,
    last_synced_at: datetime | None,
    last_error: str | None,
    refresh_expires_at: datetime | None,
    now: datetime,
) -> CatalogSourceHealth:
    """Đánh giá sức khỏe nguồn đồng bộ ngoài theo kết quả gần nhất & hạn OAuth token."""
    if not configured:
        return CatalogSourceHealth(source, "not_configured", None, None, False)

    if source in ("shopee", "tiktok") and not has_credentials:
        return CatalogSourceHealth(
            source, "misconfigured", "missing_credentials", last_synced_at, False
        )

    if refresh_expires_at is not None and refresh_expires_at <= now:
        return CatalogSourceHealth(
            source, "auth_expired", "refresh_token_expired", last_synced_at, True
        )

    err = (last_error or "").strip().lower()
    if err in ("auth_expired", "token_rejected", "invalid_access_token", "invalid_grant"):
        return CatalogSourceHealth(source, "auth_expired", err, last_synced_at, True)
    if err in ("rate_limited", "http_429"):
        return CatalogSourceHealth(source, "rate_limited", err, last_synced_at, True)
    if err in ("misconfigured", "invalid_sheet_reference", "service_account_not_configured"):
        return CatalogSourceHealth(source, "misconfigured", err, last_synced_at, True)

    if last_synced_at is None:
        if last_run_status == "failed":
            return CatalogSourceHealth(source, "misconfigured", err or "sync_failed", None, True)
        return CatalogSourceHealth(source, "stale", "never_synced", None, True)

    is_stale = (now - last_synced_at) > STALE_AFTER
    if is_stale:
        return CatalogSourceHealth(source, "stale", "sync_overdue", last_synced_at, True)

    if last_run_status == "failed" and err:
        return CatalogSourceHealth(source, "stale", err, last_synced_at, True)

    return CatalogSourceHealth(source, "healthy", None, last_synced_at, False)
