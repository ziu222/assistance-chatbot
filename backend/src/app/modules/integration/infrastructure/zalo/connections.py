"""Truy vấn kết nối Zalo OA và giải mã credentials theo yêu cầu (O5, ADR-0036)."""

import logging
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.infrastructure.crypto import (
    CredentialsKeyNotConfigured,
    InvalidEncryptedPayload,
    decrypt_json,
    encrypt_json,
)

log = logging.getLogger(__name__)

# Chỉ lấy kết nối Zalo OA đang active thuộc tenant đang active.
_ACTIVE = (
    "SELECT c.id, c.tenant_id, c.external_account_id, c.credentials_encrypted "
    "FROM channel_connections c "
    "JOIN tenants t ON t.id = c.tenant_id "
    "WHERE c.provider = 'zalo_oa' AND c.status = 'active' AND t.status = 'active' "
    "  AND c.credentials_encrypted IS NOT NULL AND "
)


@dataclass(frozen=True)
class ZaloConnection:
    id: UUID
    tenant_id: UUID
    oa_id: str
    app_id: str
    oa_secret_key: str
    access_token: str
    refresh_token: str


def _to_connection(row, credentials_key: str) -> ZaloConnection | None:
    if row is None or not row.credentials_encrypted:
        return None
    try:
        creds = decrypt_json(row.credentials_encrypted, credentials_key)
    except (CredentialsKeyNotConfigured, InvalidEncryptedPayload):
        log.warning(
            "failed to decrypt zalo_oa credentials",
            extra={"connection_id": str(row.id)},
        )
        return None
    return ZaloConnection(
        id=row.id,
        tenant_id=row.tenant_id,
        oa_id=str(row.external_account_id or ""),
        app_id=str(creds.get("app_id") or ""),
        oa_secret_key=str(creds.get("oa_secret_key") or ""),
        access_token=str(creds.get("access_token") or ""),
        refresh_token=str(creds.get("refresh_token") or ""),
    )


async def by_oa_id(
    session: AsyncSession, oa_id: str, credentials_key: str
) -> ZaloConnection | None:
    """Tìm kết nối Zalo OA active theo `oa_id` (`external_account_id`)."""
    if not oa_id:
        return None
    row = (
        await session.execute(
            text(_ACTIVE + "c.external_account_id = :oa_id"),
            {"oa_id": oa_id},
        )
    ).first()
    return _to_connection(row, credentials_key)


async def by_connection_id(
    session: AsyncSession, tenant_id: UUID, connection_id: UUID, credentials_key: str
) -> ZaloConnection | None:
    """Tìm kết nối Zalo OA active theo `(tenant_id, connection_id)` dùng cho chiều gửi."""
    row = (
        await session.execute(
            text(_ACTIVE + "c.tenant_id = :t AND c.id = :id"),
            {"t": tenant_id, "id": connection_id},
        )
    ).first()
    return _to_connection(row, credentials_key)


async def update_tokens(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    connection_id: UUID,
    access_token: str,
    refresh_token: str | None,
    credentials_key: str,
) -> bool:
    """Cập nhật cặp `access_token` / `refresh_token` mới sau khi refresh OAuth v4 (khóa FOR UPDATE)."""
    row = (
        await session.execute(
            text(
                "SELECT credentials_encrypted FROM channel_connections "
                "WHERE tenant_id = :t AND id = :id AND provider = 'zalo_oa' "
                "FOR UPDATE"
            ),
            {"t": tenant_id, "id": connection_id},
        )
    ).first()
    if row is None or not row.credentials_encrypted:
        return False
    try:
        creds = decrypt_json(row.credentials_encrypted, credentials_key)
    except (CredentialsKeyNotConfigured, InvalidEncryptedPayload):
        log.warning(
            "failed to decrypt zalo_oa credentials during token refresh",
            extra={"connection_id": str(connection_id)},
        )
        return False
    creds["access_token"] = access_token
    if refresh_token:
        creds["refresh_token"] = refresh_token
    encrypted = encrypt_json(creds, credentials_key)
    await session.execute(
        text(
            "UPDATE channel_connections SET credentials_encrypted = :cred "
            "WHERE tenant_id = :t AND id = :id AND provider = 'zalo_oa'"
        ),
        {"cred": encrypted, "t": tenant_id, "id": connection_id},
    )
    return True
