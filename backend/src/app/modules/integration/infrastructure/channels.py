"""Truy cập và quản lý kết nối kênh bán hàng (`channel_connections`) với credentials mã hóa."""

import json
import logging
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.integration.domain.channels import (
    InvalidChannelInput,
    normalize_account_id,
    normalize_allowed_origins,
    normalize_page_id,
    normalize_secret,
    normalize_webchat_public_config,
    verify_token_hash,
)
from app.modules.integration.domain.origin import is_wildcard_origin, valid_origins
from app.modules.integration.infrastructure.webchat.connections import PUBLIC_CONFIG_KEYS
from app.shared.infrastructure.crypto import InvalidEncryptedPayload, decrypt_json, encrypt_json

log = logging.getLogger(__name__)

_ALLOWED_STATUS = frozenset({"active", "disabled"})


class ChannelAlreadyExists(Exception):
    """Đã tồn tại kết nối active cho cùng provider và `external_account_id`."""


class ChannelNotFound(Exception):
    """Không tìm thấy kết nối thuộc tenant hiện tại."""


@dataclass(frozen=True)
class ChannelSummary:
    id: UUID
    provider: str
    external_account_id: str | None
    status: str
    public_key: str | None
    has_credentials: bool
    created_at: datetime
    allowed_origins: tuple[str, ...] = ()
    allow_wildcard: bool = False
    public_config: dict[str, Any] | None = None
    last_seen_origin: str | None = None
    last_seen_at: str | None = None
    env: str | None = None


def _is_unique_external_violation(exc: IntegrityError) -> bool:
    constraint = getattr(exc.orig, "constraint_name", None)
    return constraint == "uq_channel_connection_external" or (
        "uq_channel_connection_external" in str(exc)
    )


def _to_summary(row) -> ChannelSummary:
    cfg = row.config if isinstance(getattr(row, "config", None), dict) else {}
    is_webchat = row.provider == "webchat"
    allow_wildcard = bool(cfg.get("allow_wildcard", False)) if is_webchat else False
    origins = (
        tuple(valid_origins(cfg.get("allowed_origins"), allow_wildcard=allow_wildcard))
        if is_webchat
        else ()
    )
    pub_cfg = {k: cfg[k] for k in PUBLIC_CONFIG_KEYS if k in cfg} if is_webchat else None
    raw_origin = cfg.get("last_seen_origin") if is_webchat else None
    raw_seen_at = cfg.get("last_seen_at") if is_webchat else None
    raw_env = cfg.get("env")
    return ChannelSummary(
        id=row.id,
        provider=row.provider,
        external_account_id=row.external_account_id,
        status=row.status,
        public_key=row.public_key,
        has_credentials=bool(row.has_credentials),
        created_at=row.created_at,
        allowed_origins=origins,
        allow_wildcard=allow_wildcard,
        public_config=pub_cfg,
        last_seen_origin=raw_origin if isinstance(raw_origin, str) else None,
        last_seen_at=raw_seen_at if isinstance(raw_seen_at, str) else None,
        env=raw_env if isinstance(raw_env, str) else None,
    )


async def list_channels(s: AsyncSession, tenant_id: UUID) -> list[ChannelSummary]:
    """Liệt kê kết nối kênh của tenant (không bao giờ trả plaintext credentials)."""
    rows = await s.execute(
        text(
            "SELECT id, provider, external_account_id, status, public_key, config, "
            "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at "
            "FROM channel_connections WHERE tenant_id = :t ORDER BY created_at ASC, id ASC"
        ),
        {"t": tenant_id},
    )
    return [_to_summary(r) for r in rows]


async def create_webchat_channel(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    allowed_origins: list[str],
    allow_wildcard: bool = False,
    greeting: str | None = None,
    privacy_url: str | None = None,
) -> ChannelSummary:
    """Tạo kết nối widget webchat mới với `public_key` ngẫu nhiên và allowlist origin."""
    origins = normalize_allowed_origins(allowed_origins, allow_wildcard=allow_wildcard)
    pub = normalize_webchat_public_config(greeting=greeting, privacy_url=privacy_url)
    cfg: dict[str, Any] = {"allowed_origins": origins} | pub
    if any(is_wildcard_origin(o) for o in origins):
        cfg["allow_wildcard"] = True
    conn_id = uuid4()
    public_key = f"wc_{secrets.token_urlsafe(18)}"
    row = (
        await s.execute(
            text(
                "INSERT INTO channel_connections "
                "(id, tenant_id, provider, status, public_key, config) "
                "VALUES (:id, :t, 'webchat', 'active', :pk, CAST(:cfg AS jsonb)) "
                "RETURNING id, provider, external_account_id, status, public_key, config, "
                "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at"
            ),
            {"id": conn_id, "t": tenant_id, "pk": public_key, "cfg": json.dumps(cfg)},
        )
    ).one()
    return _to_summary(row)


async def create_messenger_channel(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    page_id: str,
    page_access_token: str,
    app_secret: str,
    verify_token: str,
    credentials_key: str,
) -> ChannelSummary:
    """Tạo kết nối Messenger mới với credentials mã hóa Fernet và `verify_token_hash`."""
    clean_page_id = normalize_page_id(page_id)
    clean_pat = normalize_secret(page_access_token, "page_access_token")
    clean_secret = normalize_secret(app_secret, "app_secret")
    clean_verify = normalize_secret(verify_token, "verify_token")

    encrypted = encrypt_json(
        {
            "page_access_token": clean_pat,
            "app_secret": clean_secret,
            "verify_token": clean_verify,
        },
        credentials_key,
    )
    cfg = {"verify_token_hash": verify_token_hash(clean_verify)}
    conn_id = uuid4()
    try:
        row = (
            await s.execute(
                text(
                    "INSERT INTO channel_connections "
                    "(id, tenant_id, provider, external_account_id, status, config, "
                    " credentials_encrypted) "
                    "VALUES (:id, :t, 'messenger', :ext, 'active', CAST(:cfg AS jsonb), :cred) "
                    "RETURNING id, provider, external_account_id, status, public_key, "
                    "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at"
                ),
                {
                    "id": conn_id,
                    "t": tenant_id,
                    "ext": clean_page_id,
                    "cfg": json.dumps(cfg),
                    "cred": encrypted,
                },
            )
        ).one()
    except IntegrityError as exc:
        if _is_unique_external_violation(exc):
            raise ChannelAlreadyExists from exc
        raise

    log.info(
        "messenger channel connected",
        extra={"tenant_id": str(tenant_id), "connection_id": str(conn_id)},
    )
    return _to_summary(row)


async def create_zalo_channel(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    oa_id: str,
    app_id: str,
    oa_secret_key: str,
    access_token: str,
    refresh_token: str,
    credentials_key: str,
) -> ChannelSummary:
    """Tạo kết nối Zalo OA mới với credentials mã hóa Fernet."""
    clean_oa_id = normalize_account_id(oa_id, "oa_id")
    clean_app_id = normalize_account_id(app_id, "app_id")
    clean_secret = normalize_secret(oa_secret_key, "oa_secret_key")
    clean_access = normalize_secret(access_token, "access_token")
    clean_refresh = normalize_secret(refresh_token, "refresh_token")

    encrypted = encrypt_json(
        {
            "app_id": clean_app_id,
            "oa_secret_key": clean_secret,
            "access_token": clean_access,
            "refresh_token": clean_refresh,
        },
        credentials_key,
    )
    conn_id = uuid4()
    try:
        row = (
            await s.execute(
                text(
                    "INSERT INTO channel_connections "
                    "(id, tenant_id, provider, external_account_id, status, config, "
                    " credentials_encrypted) "
                    "VALUES (:id, :t, 'zalo_oa', :ext, 'active', '{}'::jsonb, :cred) "
                    "RETURNING id, provider, external_account_id, status, public_key, config, "
                    "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at"
                ),
                {
                    "id": conn_id,
                    "t": tenant_id,
                    "ext": clean_oa_id,
                    "cred": encrypted,
                },
            )
        ).one()
    except IntegrityError as exc:
        if _is_unique_external_violation(exc):
            raise ChannelAlreadyExists from exc
        raise

    log.info(
        "zalo_oa channel connected",
        extra={"tenant_id": str(tenant_id), "connection_id": str(conn_id)},
    )
    return _to_summary(row)


async def create_marketplace_channel(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    provider: str,
    env: str,
    external_account_id: str,
    signing_secret: str,
    access_token: str,
    refresh_token: str | None = None,
    partner_id: str | None = None,
    app_key: str | None = None,
    shop_cipher: str | None = None,
    credentials_key: str,
) -> ChannelSummary:
    """Create Shopee / TikTok / Pancake chat channel with Fernet-encrypted credentials."""
    if provider not in ("shopee", "tiktok", "pancake_shopee", "pancake_tiktok"):
        raise InvalidChannelInput("unsupported marketplace provider")
    if env not in ("sandbox", "live"):
        raise InvalidChannelInput("env must be sandbox or live")
    clean_ext = normalize_account_id(external_account_id, "external_account_id")
    clean_secret = normalize_secret(signing_secret, "signing_secret")
    clean_access = normalize_secret(access_token, "access_token")

    creds: dict[str, Any] = {
        "signing_secret": clean_secret,
        "access_token": clean_access,
    }
    if refresh_token and refresh_token.strip():
        creds["refresh_token"] = normalize_secret(refresh_token, "refresh_token")
    if partner_id and partner_id.strip():
        creds["partner_id"] = normalize_account_id(partner_id, "partner_id")
    if app_key and app_key.strip():
        creds["app_key"] = normalize_account_id(app_key, "app_key")

    cfg: dict[str, Any] = {"env": env, "chat_adapter_enabled": True}
    if shop_cipher and shop_cipher.strip():
        cfg["shop_cipher"] = shop_cipher.strip()

    encrypted = encrypt_json(creds, credentials_key)
    conn_id = uuid4()
    try:
        row = (
            await s.execute(
                text(
                    "INSERT INTO channel_connections "
                    "(id, tenant_id, provider, external_account_id, status, config, "
                    " credentials_encrypted) "
                    "VALUES (:id, :t, :p, :ext, 'active', CAST(:cfg AS jsonb), :cred) "
                    "RETURNING id, provider, external_account_id, status, public_key, config, "
                    "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at"
                ),
                {
                    "id": conn_id,
                    "t": tenant_id,
                    "p": provider,
                    "ext": clean_ext,
                    "cfg": json.dumps(cfg),
                    "cred": encrypted,
                },
            )
        ).one()
    except IntegrityError as exc:
        if _is_unique_external_violation(exc):
            raise ChannelAlreadyExists from exc
        raise

    log.info(
        "marketplace chat channel connected",
        extra={"tenant_id": str(tenant_id), "connection_id": str(conn_id), "provider": provider},
    )
    return _to_summary(row)


async def update_channel(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    connection_id: UUID,
    status: str | None = None,
    page_access_token: str | None = None,
    app_secret: str | None = None,
    verify_token: str | None = None,
    app_id: str | None = None,
    oa_secret_key: str | None = None,
    access_token: str | None = None,
    refresh_token: str | None = None,
    allowed_origins: list[str] | None = None,
    allow_wildcard: bool = False,
    greeting: str | None = None,
    privacy_url: str | None = None,
    credentials_key: str,
) -> ChannelSummary:
    """Cập nhật trạng thái, xoay vòng credentials (messenger/zalo_oa) hoặc cấu hình webchat."""
    wants_messenger = any(v is not None for v in (page_access_token, app_secret, verify_token))
    wants_zalo = any(v is not None for v in (app_id, oa_secret_key, access_token, refresh_token))
    wants_webchat = any(v is not None for v in (allowed_origins, greeting, privacy_url))
    if status is None and not wants_messenger and not wants_zalo and not wants_webchat:
        raise InvalidChannelInput("At least one field must be provided")
    if status is not None and status not in _ALLOWED_STATUS:
        raise InvalidChannelInput("status must be 'active' or 'disabled'")

    row = (
        await s.execute(
            text(
                "SELECT id, provider, external_account_id, status, public_key, config, "
                "credentials_encrypted, created_at "
                "FROM channel_connections WHERE tenant_id = :t AND id = :id FOR UPDATE"
            ),
            {"t": tenant_id, "id": connection_id},
        )
    ).first()
    if row is None:
        raise ChannelNotFound

    if wants_messenger and row.provider != "messenger":
        raise InvalidChannelInput(
            "Messenger credentials rotation is only supported for messenger connections"
        )
    if wants_zalo and row.provider != "zalo_oa":
        raise InvalidChannelInput(
            "Zalo OA credentials rotation is only supported for zalo_oa connections"
        )
    if wants_webchat and row.provider != "webchat":
        raise InvalidChannelInput("Widget configuration is only supported for webchat connections")

    clean_updates: dict[str, str] = {}
    if page_access_token is not None:
        clean_updates["page_access_token"] = normalize_secret(
            page_access_token, "page_access_token"
        )
    if app_secret is not None:
        clean_updates["app_secret"] = normalize_secret(app_secret, "app_secret")
    if verify_token is not None:
        clean_updates["verify_token"] = normalize_secret(verify_token, "verify_token")
    if app_id is not None:
        clean_updates["app_id"] = normalize_account_id(app_id, "app_id")
    if oa_secret_key is not None:
        clean_updates["oa_secret_key"] = normalize_secret(oa_secret_key, "oa_secret_key")
    if access_token is not None:
        clean_updates["access_token"] = normalize_secret(access_token, "access_token")
    if refresh_token is not None:
        clean_updates["refresh_token"] = normalize_secret(refresh_token, "refresh_token")

    new_credentials_encrypted = row.credentials_encrypted
    new_config = dict(row.config or {})
    if wants_webchat:
        if allowed_origins is not None:
            origins = normalize_allowed_origins(allowed_origins, allow_wildcard=allow_wildcard)
            new_config["allowed_origins"] = origins
            if any(is_wildcard_origin(o) for o in origins):
                new_config["allow_wildcard"] = True
            else:
                new_config.pop("allow_wildcard", None)
        pub = normalize_webchat_public_config(greeting=greeting, privacy_url=privacy_url)
        if greeting is not None:
            if "greeting" in pub:
                new_config["greeting"] = pub["greeting"]
            else:
                new_config.pop("greeting", None)
        if privacy_url is not None:
            if "privacy_url" in pub:
                new_config["privacy_url"] = pub["privacy_url"]
            else:
                new_config.pop("privacy_url", None)
    if clean_updates:
        full_count = 3 if row.provider == "messenger" else 4
        if len(clean_updates) == full_count:
            creds: dict[str, str] = {}
        elif row.credentials_encrypted:
            try:
                creds = decrypt_json(row.credentials_encrypted, credentials_key)
            except InvalidEncryptedPayload as exc:
                raise InvalidChannelInput(
                    "Existing credentials cannot be decrypted; provide all credential fields"
                ) from exc
        else:
            creds = {}
        creds.update(clean_updates)
        new_credentials_encrypted = encrypt_json(creds, credentials_key)
        if "verify_token" in clean_updates:
            new_config["verify_token_hash"] = verify_token_hash(clean_updates["verify_token"])

    new_status = status if status is not None else row.status
    try:
        updated = (
            await s.execute(
                text(
                    "UPDATE channel_connections "
                    "SET status = :st, config = CAST(:cfg AS jsonb), "
                    "    credentials_encrypted = :cred "
                    "WHERE tenant_id = :t AND id = :id "
                    "RETURNING id, provider, external_account_id, status, public_key, config, "
                    "(credentials_encrypted IS NOT NULL) AS has_credentials, created_at"
                ),
                {
                    "st": new_status,
                    "cfg": json.dumps(new_config),
                    "cred": new_credentials_encrypted,
                    "t": tenant_id,
                    "id": connection_id,
                },
            )
        ).one()
    except IntegrityError as exc:
        if _is_unique_external_violation(exc):
            raise ChannelAlreadyExists from exc
        raise

    log.info(
        "channel connection updated",
        extra={
            "tenant_id": str(tenant_id),
            "connection_id": str(connection_id),
            "status": new_status,
            "rotated_fields": sorted(clean_updates),
        },
    )
    return _to_summary(updated)
