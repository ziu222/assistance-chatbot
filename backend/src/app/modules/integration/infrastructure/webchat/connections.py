import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.integration.domain.origin import valid_origins
from app.shared.domain.locale_pack import DEFAULT_LOCALE

PUBLIC_CONFIG_KEYS = ("greeting", "theme", "privacy_url")

# Chỉ connection webchat đang active của tenant đang active.
_ACTIVE = (
    "SELECT c.id, c.tenant_id, c.config, t.default_locale, t.supported_locales "
    "FROM channel_connections c "
    "JOIN tenants t ON t.id = c.tenant_id "
    "WHERE c.provider = 'webchat' AND c.status = 'active' AND t.status = 'active' AND "
)


@dataclass(frozen=True)
class WebchatConnection:
    id: UUID
    tenant_id: UUID
    allowed_origins: list[str]
    public_config: dict[str, Any]
    default_locale: str = DEFAULT_LOCALE
    supported_locales: tuple[str, ...] = (DEFAULT_LOCALE,)


def _row(row) -> WebchatConnection | None:
    if row is None:
        return None
    config = row.config or {}
    allow_wildcard = bool(config.get("allow_wildcard", False))
    return WebchatConnection(
        row.id,
        row.tenant_id,
        valid_origins(config.get("allowed_origins"), allow_wildcard=allow_wildcard),
        {k: config[k] for k in PUBLIC_CONFIG_KEYS if k in config},
        default_locale=row.default_locale or DEFAULT_LOCALE,
        supported_locales=tuple(row.supported_locales or (DEFAULT_LOCALE,)),
    )


async def by_public_key(session: AsyncSession, public_key: str) -> WebchatConnection | None:
    row = (await session.execute(text(_ACTIVE + "c.public_key = :k"), {"k": public_key})).first()
    return _row(row)


async def by_id(
    session: AsyncSession, tenant_id: UUID, connection_id: UUID
) -> WebchatConnection | None:
    row = (
        await session.execute(
            text(_ACTIVE + "c.tenant_id = :t AND c.id = :id"),
            {"t": tenant_id, "id": connection_id},
        )
    ).first()
    return _row(row)


async def record_embed_seen(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    connection_id: UUID,
    origin: str,
    seen_at: datetime,
) -> None:
    """Ghi nhận thụ động origin hợp lệ gần nhất đã nhúng widget (không lưu IP hay nội dung)."""
    patch = json.dumps(
        {
            "last_seen_origin": origin,
            "last_seen_at": seen_at.isoformat(),
        }
    )
    await session.execute(
        text(
            "UPDATE channel_connections "
            "SET config = COALESCE(config, '{}'::jsonb) || CAST(:patch AS jsonb) "
            "WHERE tenant_id = :t AND id = :id AND provider = 'webchat'"
        ),
        {"t": tenant_id, "id": connection_id, "patch": patch},
    )
