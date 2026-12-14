"""Tầng Application CQS cho Knowledge MDM & Marketplace Catalog Sources (Phase B5 BLL)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.knowledge.domain.marketplace import AuthMode, MarketplaceEnv, MarketplaceProvider
from app.modules.knowledge.domain.mdm import (
    CatalogSourceHealth,
    MdmDomainError,
    assert_manual_editable,
)
from app.modules.knowledge.infrastructure.catalog import SyncResult, get_catalog_item
from app.modules.knowledge.infrastructure.catalog_sync import get_source_config, recent_runs
from app.modules.knowledge.infrastructure.marketplace_sync import (
    MarketplaceSourceSummary,
    MarketplaceSyncError,
    get_marketplace_source,
    load_sources_health,
    save_marketplace_source,
    sync_marketplace_source,
)
from app.shared.application.bll import (
    ActorContext,
    BusinessRuleViolation,
    ResourceNotFoundError,
)
from app.shared.domain.rbac import Capability
from app.shared.infrastructure.crypto import CredentialsKeyNotConfigured


@dataclass(frozen=True)
class ConfigureMarketplaceSourceCommand:
    provider: MarketplaceProvider
    env: MarketplaceEnv
    auth_mode: AuthMode
    shop_id: str
    shop_cipher: str | None
    credentials: dict[str, Any]
    credentials_key: str


@dataclass(frozen=True)
class TriggerMarketplaceSyncCommand:
    provider: MarketplaceProvider
    credentials_key: str


@dataclass(frozen=True)
class UpdateCatalogItemCommand:
    item_id: UUID
    name: str | None = None
    price_vnd: int | None = None


class GetCatalogSourcesHandler:
    def __init__(self, session: AsyncSession, credentials_key: str) -> None:
        self._s = session
        self._key = credentials_key

    async def handle(self, actor: ActorContext) -> dict[str, Any]:
        actor.require(Capability.KNOWLEDGE_READ)
        sheets = await get_source_config(self._s, actor.tenant_id, "sheets")
        shopee = await get_marketplace_source(self._s, actor.tenant_id, "shopee")
        tiktok = await get_marketplace_source(self._s, actor.tenant_id, "tiktok")
        runs = await recent_runs(self._s, actor.tenant_id)
        health = await load_sources_health(self._s, actor.tenant_id, self._key)
        return {
            "sheets": sheets,
            "shopee": _summary_json(shopee),
            "tiktok": _summary_json(tiktok),
            "health": [_health_json(h) for h in health],
            "runs": runs,
        }


def _summary_json(s: MarketplaceSourceSummary | None) -> dict[str, Any] | None:
    if s is None:
        return None
    return {
        "source": s.source,
        "env": s.env,
        "auth_mode": s.auth_mode,
        "shop_id": s.shop_id,
        "shop_cipher": s.shop_cipher,
        "has_credentials": s.has_credentials,
        "health_error": s.health_error,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _health_json(h: CatalogSourceHealth) -> dict[str, Any]:
    return {
        "source": h.source,
        "status": h.status,
        "reason": h.reason,
        "last_synced_at": h.last_synced_at.isoformat() if h.last_synced_at else None,
        "stale": h.stale,
    }


class ConfigureMarketplaceSourceHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(
        self, actor: ActorContext, command: ConfigureMarketplaceSourceCommand
    ) -> dict[str, Any]:
        actor.require(Capability.KNOWLEDGE_MANAGE)
        try:
            saved = await save_marketplace_source(
                self._s,
                tenant_id=actor.tenant_id,
                source=command.provider,
                env=command.env,
                auth_mode=command.auth_mode,
                shop_id=command.shop_id,
                shop_cipher=command.shop_cipher,
                credentials=command.credentials,
                credentials_key=command.credentials_key,
            )
        except CredentialsKeyNotConfigured as exc:
            raise BusinessRuleViolation(
                "credentials_key_missing",
                "Chưa cấu hình khóa mã hóa CHANNEL_CREDENTIALS_KEY trên máy chủ.",
                status=503,
            ) from exc
        except MarketplaceSyncError as exc:
            raise BusinessRuleViolation(exc.code, exc.message) from exc
        return _summary_json(saved) or {}


class TriggerMarketplaceSyncHandler:
    def __init__(self, factory: async_sessionmaker[AsyncSession], http: httpx.AsyncClient) -> None:
        self._factory = factory
        self._http = http

    async def execute(
        self, actor: ActorContext, command: TriggerMarketplaceSyncCommand
    ) -> tuple[str, SyncResult]:
        actor.require(Capability.KNOWLEDGE_MANAGE)
        return await sync_marketplace_source(
            self._factory,
            tenant_id=actor.tenant_id,
            source=command.provider,
            credentials_key=command.credentials_key,
            http=self._http,
        )


class UpdateCatalogItemHandler:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def execute(
        self, actor: ActorContext, command: UpdateCatalogItemCommand
    ) -> dict[str, Any]:
        actor.require(Capability.KNOWLEDGE_MANAGE)
        item = await get_catalog_item(self._s, actor.tenant_id, command.item_id)
        if item is None:
            raise ResourceNotFoundError("not_found", "Catalog item not found")
        try:
            assert_manual_editable(item.source)
        except MdmDomainError as exc:
            raise BusinessRuleViolation(exc.code, exc.message, details=exc.details) from exc

        sets: list[str] = []
        params: dict[str, Any] = {"t": actor.tenant_id, "id": command.item_id}
        if command.name is not None:
            sets.append("name = :name")
            params["name"] = command.name.strip()
        if command.price_vnd is not None:
            sets.append("price_vnd = :price")
            params["price"] = command.price_vnd
        if sets:
            await self._s.execute(
                text(
                    f"UPDATE catalog_items SET {', '.join(sets)}, synced_at = now() "
                    "WHERE tenant_id = :t AND id = :id"
                ),
                params,
            )
        updated = await get_catalog_item(self._s, actor.tenant_id, command.item_id)
        assert updated is not None
        return {
            "id": str(updated.id),
            "sku": updated.sku,
            "name": updated.name,
            "description": updated.description,
            "price_vnd": updated.price_vnd,
            "variants": updated.variants,
            "source": updated.source,
            "editable": True,
        }
