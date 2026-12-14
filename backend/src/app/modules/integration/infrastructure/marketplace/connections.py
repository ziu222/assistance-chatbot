"""Query and decrypt marketplace / aggregator chat connections (Phase B7)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.integration.domain.marketplace_chat import MARKETPLACE_CHAT_PROVIDERS
from app.shared.infrastructure.crypto import (
    CredentialsKeyNotConfigured,
    InvalidEncryptedPayload,
    decrypt_json,
)

log = logging.getLogger(__name__)

_ACTIVE = (
    "SELECT c.id, c.tenant_id, c.provider, c.external_account_id, c.config, "
    "       c.credentials_encrypted "
    "FROM channel_connections c "
    "JOIN tenants t ON t.id = c.tenant_id "
    "WHERE c.status = 'active' AND t.status = 'active' "
    "  AND c.credentials_encrypted IS NOT NULL AND "
)


@dataclass(frozen=True)
class MarketplaceChatConnection:
    id: UUID
    tenant_id: UUID
    provider: str
    external_account_id: str
    env: Literal["sandbox", "live"]
    partner_id: str = ""
    app_key: str = ""
    shop_cipher: str = ""
    signing_secret: str = ""
    access_token: str = ""
    refresh_token: str = ""


def _to_connection(row, credentials_key: str) -> MarketplaceChatConnection | None:
    if row is None or not row.credentials_encrypted:
        return None
    if row.provider not in MARKETPLACE_CHAT_PROVIDERS:
        return None
    try:
        creds = decrypt_json(row.credentials_encrypted, credentials_key)
    except (CredentialsKeyNotConfigured, InvalidEncryptedPayload):
        log.warning(
            "failed to decrypt marketplace chat credentials",
            extra={"connection_id": str(row.id), "provider": row.provider},
        )
        return None
    cfg = row.config if isinstance(row.config, dict) else {}
    env_raw = str(cfg.get("env") or "sandbox").lower()
    env: Literal["sandbox", "live"] = "live" if env_raw == "live" else "sandbox"
    return MarketplaceChatConnection(
        id=row.id,
        tenant_id=row.tenant_id,
        provider=str(row.provider),
        external_account_id=str(row.external_account_id or ""),
        env=env,
        partner_id=str(creds.get("partner_id") or ""),
        app_key=str(creds.get("app_key") or ""),
        shop_cipher=str(cfg.get("shop_cipher") or creds.get("shop_cipher") or ""),
        signing_secret=str(
            creds.get("signing_secret")
            or creds.get("partner_key")
            or creds.get("app_secret")
            or creds.get("webhook_secret")
            or ""
        ),
        access_token=str(creds.get("access_token") or creds.get("page_access_token") or ""),
        refresh_token=str(creds.get("refresh_token") or ""),
    )


async def by_external_account(
    session: AsyncSession,
    provider: str,
    external_account_id: str,
    credentials_key: str,
) -> MarketplaceChatConnection | None:
    if provider not in MARKETPLACE_CHAT_PROVIDERS or not external_account_id:
        return None
    row = (
        await session.execute(
            text(_ACTIVE + "c.provider = :p AND c.external_account_id = :ext"),
            {"p": provider, "ext": external_account_id},
        )
    ).first()
    return _to_connection(row, credentials_key)


async def by_connection_id(
    session: AsyncSession,
    tenant_id: UUID,
    connection_id: UUID,
    credentials_key: str,
) -> MarketplaceChatConnection | None:
    row = (
        await session.execute(
            text(_ACTIVE + "c.tenant_id = :t AND c.id = :id"),
            {"t": tenant_id, "id": connection_id},
        )
    ).first()
    return _to_connection(row, credentials_key)
