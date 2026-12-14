"""Đồng bộ Catalog Shopee & TikTok Shop (Sandbox/Live) kèm Fernet & TokenRefreshCoordinator."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.knowledge.domain.catalog_source import NormalizedItem
from app.modules.knowledge.domain.marketplace import (
    SHOPEE_BASE_URLS,
    TIKTOK_AUTH_BASE_URL,
    TIKTOK_BASE_URLS,
    AuthMode,
    MarketplaceEnv,
    MarketplaceProvider,
    map_shopee_items,
    map_tiktok_items,
    redact_url_secrets,
    sign_shopee_public,
    sign_shopee_shop,
    sign_tiktok_v2,
)
from app.modules.knowledge.domain.mdm import (
    TOKEN_REFRESH_BUFFER,
    CatalogSourceHealth,
    evaluate_source_health,
)
from app.modules.knowledge.infrastructure.catalog import SyncResult, record_sync_run, sync_catalog
from app.shared.infrastructure.crypto import (
    CredentialsKeyNotConfigured,
    InvalidEncryptedPayload,
    decrypt_json,
    encrypt_json,
)

log = logging.getLogger(__name__)

_HTTP_TIMEOUT_S = 15.0
_MAX_429_RETRIES = 3


class MarketplaceSyncError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class MarketplaceSourceSummary:
    source: MarketplaceProvider
    env: MarketplaceEnv
    auth_mode: AuthMode
    shop_id: str | None
    shop_cipher: str | None
    has_credentials: bool
    health_error: str | None
    updated_at: datetime | None


async def save_marketplace_source(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    source: MarketplaceProvider,
    env: MarketplaceEnv,
    auth_mode: AuthMode,
    shop_id: str,
    shop_cipher: str | None,
    credentials: dict[str, Any],
    credentials_key: str,
) -> MarketplaceSourceSummary:
    """Lưu cấu hình nguồn sàn và mã hóa toàn bộ secret/token bằng Fernet."""
    existing = (
        await s.execute(
            text(
                "SELECT credentials_encrypted FROM catalog_sources "
                "WHERE tenant_id = :t AND source = :src"
            ),
            {"t": tenant_id, "src": source},
        )
    ).first()
    merged_creds: dict[str, Any] = {}
    if existing and existing.credentials_encrypted:
        try:
            merged_creds = decrypt_json(existing.credentials_encrypted, credentials_key)
        except InvalidEncryptedPayload:
            merged_creds = {}
    for k, v in credentials.items():
        if v is not None and str(v).strip() != "":
            merged_creds[k] = v

    if not merged_creds:
        raise MarketplaceSyncError("missing_credentials", "Chưa cung cấp credentials kết nối sàn.")

    encrypted = encrypt_json(merged_creds, credentials_key)
    cfg: dict[str, Any] = {"shop_id": shop_id.strip()}
    if shop_cipher:
        cfg["shop_cipher"] = shop_cipher.strip()

    row = (
        await s.execute(
            text(
                "INSERT INTO catalog_sources "
                "(tenant_id, source, config, credentials_encrypted, env, auth_mode, health_error) "
                "VALUES (:t, :src, CAST(:cfg AS jsonb), :cred, :env, :auth, NULL) "
                "ON CONFLICT (tenant_id, source) DO UPDATE SET "
                "config = EXCLUDED.config, credentials_encrypted = EXCLUDED.credentials_encrypted, "
                "env = EXCLUDED.env, auth_mode = EXCLUDED.auth_mode, "
                "health_error = NULL, updated_at = now() "
                "RETURNING updated_at"
            ),
            {
                "t": tenant_id,
                "src": source,
                "cfg": json.dumps(cfg),
                "cred": encrypted,
                "env": env,
                "auth": auth_mode,
            },
        )
    ).one()

    return MarketplaceSourceSummary(
        source=source,
        env=env,
        auth_mode=auth_mode,
        shop_id=cfg.get("shop_id"),
        shop_cipher=cfg.get("shop_cipher"),
        has_credentials=True,
        health_error=None,
        updated_at=row.updated_at,
    )


async def get_marketplace_source(
    s: AsyncSession, tenant_id: UUID, source: MarketplaceProvider
) -> MarketplaceSourceSummary | None:
    row = (
        await s.execute(
            text(
                "SELECT config, env, auth_mode, (credentials_encrypted IS NOT NULL) AS has_cred, "
                "health_error, updated_at "
                "FROM catalog_sources WHERE tenant_id = :t AND source = :src"
            ),
            {"t": tenant_id, "src": source},
        )
    ).first()
    if row is None:
        return None
    cfg = dict(row.config or {})
    return MarketplaceSourceSummary(
        source=source,
        env=row.env,
        auth_mode=row.auth_mode,
        shop_id=cfg.get("shop_id"),
        shop_cipher=cfg.get("shop_cipher"),
        has_credentials=bool(row.has_cred),
        health_error=row.health_error,
        updated_at=row.updated_at,
    )


def _parse_iso(raw: Any) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def load_sources_health(
    s: AsyncSession,
    tenant_id: UUID,
    credentials_key: str,
    *,
    now: datetime | None = None,
) -> list[CatalogSourceHealth]:
    """Đánh giá sức khỏe cho tất cả nguồn ngoài (`sheets`, `shopee`, `tiktok`)."""
    now = now or datetime.now(UTC)
    src_rows = (
        await s.execute(
            text(
                "SELECT source, config, credentials_encrypted, health_error "
                "FROM catalog_sources WHERE tenant_id = :t"
            ),
            {"t": tenant_id},
        )
    ).all()
    src_by_name = {r.source: r for r in src_rows}

    run_rows = (
        await s.execute(
            text(
                "SELECT DISTINCT ON (source) source, status, errors, finished_at "
                "FROM catalog_sync_runs WHERE tenant_id = :t "
                "ORDER BY source, id DESC"
            ),
            {"t": tenant_id},
        )
    ).all()
    run_by_name = {r.source: r for r in run_rows}

    out: list[CatalogSourceHealth] = []
    for source in ("sheets", "shopee", "tiktok"):
        row = src_by_name.get(source)
        run = run_by_name.get(source)
        refresh_expires_at: datetime | None = None
        has_cred = bool(row and row.credentials_encrypted)
        if row and row.credentials_encrypted and credentials_key:
            try:
                creds = decrypt_json(row.credentials_encrypted, credentials_key)
                refresh_expires_at = _parse_iso(creds.get("refresh_expires_at"))
            except (CredentialsKeyNotConfigured, InvalidEncryptedPayload):
                has_cred = False

        last_err = row.health_error if row else None
        if not last_err and run and run.status == "failed" and run.errors:
            first_err = run.errors[0] if isinstance(run.errors, list) and run.errors else None
            if isinstance(first_err, str):
                last_err = first_err

        out.append(
            evaluate_source_health(
                source=source,
                configured=row is not None,
                has_credentials=has_cred,
                last_run_status=run.status if run else None,
                last_synced_at=run.finished_at if run else None,
                last_error=last_err,
                refresh_expires_at=refresh_expires_at,
                now=now,
            )
        )
    return out


async def _request_with_backoff(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    content: str | None = None,
    data: dict[str, Any] | None = None,
) -> httpx.Response:
    delay = 0.5
    for attempt in range(_MAX_429_RETRIES + 1):
        try:
            resp = await client.request(
                method,
                url,
                params=params,
                headers=headers,
                content=content,
                data=data,
                timeout=_HTTP_TIMEOUT_S,
            )
        except httpx.HTTPError as exc:
            log.warning(
                "marketplace http error",
                extra={"url": redact_url_secrets(url), "error": type(exc).__name__},
            )
            raise MarketplaceSyncError("network_error", "Lỗi kết nối tới API sàn.") from exc

        if resp.status_code != 429 or attempt == _MAX_429_RETRIES:
            return resp
        retry_after = resp.headers.get("Retry-After")
        wait_s = float(retry_after) if retry_after and retry_after.isdigit() else delay
        await asyncio.sleep(min(wait_s, 5.0))
        delay *= 2
    raise MarketplaceSyncError("rate_limited", "Vượt giới hạn tần suất của sàn.")


class TokenRefreshCoordinator:
    """Điều phối refresh token an toàn bằng khóa hàng DB (`FOR UPDATE`).

    Bắt buộc cho Shopee vì `refresh_token` chỉ dùng được 1 lần (single-use): nếu 2 worker cùng
    refresh song song sẽ làm hỏng token của nhau.
    """

    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        credentials_key: str,
        http: httpx.AsyncClient,
    ) -> None:
        self._factory = factory
        self._key = credentials_key
        self._http = http

    async def get_valid_context(
        self,
        tenant_id: UUID,
        source: MarketplaceProvider,
        *,
        force_refresh: bool = False,
        now: datetime | None = None,
    ) -> tuple[MarketplaceEnv, dict[str, Any], dict[str, Any]]:
        now = now or datetime.now(UTC)
        async with self._factory() as s, s.begin():
            row = (
                await s.execute(
                    text(
                        "SELECT config, credentials_encrypted, env FROM catalog_sources "
                        "WHERE tenant_id = :t AND source = :src FOR UPDATE"
                    ),
                    {"t": tenant_id, "src": source},
                )
            ).first()
            if row is None:
                raise MarketplaceSyncError("not_configured", f"Chưa cấu hình nguồn {source}.")
            if not row.credentials_encrypted:
                raise MarketplaceSyncError("misconfigured", f"Thiếu credentials cho {source}.")
            try:
                creds = decrypt_json(row.credentials_encrypted, self._key)
            except (CredentialsKeyNotConfigured, InvalidEncryptedPayload) as exc:
                raise MarketplaceSyncError(
                    "misconfigured", "Không giải mã được credentials."
                ) from exc

            cfg = dict(row.config or {})
            env: MarketplaceEnv = row.env
            token_exp = _parse_iso(creds.get("token_expires_at"))
            refresh_exp = _parse_iso(creds.get("refresh_expires_at"))
            if refresh_exp is not None and refresh_exp <= now:
                await _set_health_error(s, tenant_id, source, "auth_expired")
                raise MarketplaceSyncError(
                    "auth_expired", "Refresh token đã hết hạn, cần OAuth lại."
                )

            needs_refresh = force_refresh or (
                token_exp is not None and (token_exp - now) <= TOKEN_REFRESH_BUFFER
            )
            if needs_refresh and creds.get("refresh_token"):
                updated = await self._do_refresh(source, env, cfg, creds, now)
                creds.update(updated)
                await s.execute(
                    text(
                        "UPDATE catalog_sources SET credentials_encrypted = :c, "
                        "health_error = NULL, updated_at = now() "
                        "WHERE tenant_id = :t AND source = :src"
                    ),
                    {"c": encrypt_json(creds, self._key), "t": tenant_id, "src": source},
                )
            return env, cfg, creds

    async def _do_refresh(
        self,
        source: MarketplaceProvider,
        env: MarketplaceEnv,
        cfg: dict[str, Any],
        creds: dict[str, Any],
        now: datetime,
    ) -> dict[str, Any]:
        if source == "shopee":
            partner_id = str(creds.get("partner_id") or "")
            partner_key = str(creds.get("partner_key") or "")
            shop_id = str(cfg.get("shop_id") or "")
            refresh_token = str(creds.get("refresh_token") or "")
            if not (partner_id and partner_key and shop_id and refresh_token):
                raise MarketplaceSyncError("misconfigured", "Thiếu partner_id/partner_key/shop_id.")
            path = "/api/v2/auth/access_token/get"
            ts = int(now.timestamp())
            sign = sign_shopee_public(partner_id, path, ts, partner_key)
            url = f"{SHOPEE_BASE_URLS[env]}{path}"
            body = json.dumps(
                {
                    "refresh_token": refresh_token,
                    "partner_id": int(partner_id),
                    "shop_id": int(shop_id),
                }
            )
            resp = await _request_with_backoff(
                self._http,
                "POST",
                url,
                params={"partner_id": partner_id, "timestamp": ts, "sign": sign},
                headers={"Content-Type": "application/json"},
                content=body,
            )
            if resp.status_code == 429:
                raise MarketplaceSyncError("rate_limited", "Shopee đang giới hạn tần suất.")
            if resp.status_code >= 400:
                raise MarketplaceSyncError("auth_expired", "Làm mới token Shopee thất bại.")
            data = resp.json()
            if data.get("error"):
                raise MarketplaceSyncError(
                    "auth_expired", str(data.get("message") or data["error"])
                )
            expire_in = int(data.get("expire_in") or 14400)
            return {
                "access_token": data["access_token"],
                "refresh_token": data.get("refresh_token") or refresh_token,
                "token_expires_at": (now + timedelta(seconds=expire_in)).isoformat(),
            }

        # TikTok Shop v2 token refresh
        app_key = str(creds.get("app_key") or "")
        app_secret = str(creds.get("app_secret") or "")
        refresh_token = str(creds.get("refresh_token") or "")
        if not (app_key and app_secret and refresh_token):
            raise MarketplaceSyncError("misconfigured", "Thiếu app_key/app_secret/refresh_token.")
        url = f"{TIKTOK_AUTH_BASE_URL}/api/v2/token/refresh"
        resp = await _request_with_backoff(
            self._http,
            "GET",
            url,
            params={
                "app_key": app_key,
                "app_secret": app_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        if resp.status_code == 429:
            raise MarketplaceSyncError("rate_limited", "TikTok Shop đang giới hạn tần suất.")
        if resp.status_code >= 400:
            raise MarketplaceSyncError("auth_expired", "Làm mới token TikTok thất bại.")
        body = resp.json()
        if int(body.get("code") or 0) != 0:
            raise MarketplaceSyncError("auth_expired", str(body.get("message") or "token_rejected"))
        token_data = body.get("data") or {}
        exp_ts = token_data.get("access_token_expire_in")
        ref_ts = token_data.get("refresh_token_expire_in")
        out: dict[str, Any] = {
            "access_token": token_data["access_token"],
            "refresh_token": token_data.get("refresh_token") or refresh_token,
        }
        if exp_ts:
            out["token_expires_at"] = datetime.fromtimestamp(int(exp_ts), UTC).isoformat()
        if ref_ts:
            out["refresh_expires_at"] = datetime.fromtimestamp(int(ref_ts), UTC).isoformat()
        return out


async def _set_health_error(
    s: AsyncSession, tenant_id: UUID, source: str, error_code: str | None
) -> None:
    await s.execute(
        text(
            "UPDATE catalog_sources SET health_error = :err, updated_at = now() "
            "WHERE tenant_id = :t AND source = :src"
        ),
        {"err": error_code, "t": tenant_id, "src": source},
    )


async def _fetch_shopee_items(
    http: httpx.AsyncClient,
    env: MarketplaceEnv,
    cfg: dict[str, Any],
    creds: dict[str, Any],
) -> tuple[list[NormalizedItem], list[str]]:
    base = SHOPEE_BASE_URLS[env]
    partner_id = str(creds.get("partner_id") or "")
    partner_key = str(creds.get("partner_key") or "")
    access_token = str(creds.get("access_token") or "")
    shop_id = str(cfg.get("shop_id") or "")
    if not (partner_id and partner_key and access_token and shop_id):
        raise MarketplaceSyncError("misconfigured", "Thiếu thông tin xác thực Shopee.")

    ts = int(time.time())
    list_path = "/api/v2/product/get_item_list"
    item_ids: list[str] = []
    offset = 0
    while True:
        sign = sign_shopee_shop(partner_id, list_path, ts, access_token, shop_id, partner_key)
        resp = await _request_with_backoff(
            http,
            "GET",
            f"{base}{list_path}",
            params={
                "partner_id": partner_id,
                "timestamp": ts,
                "access_token": access_token,
                "shop_id": shop_id,
                "sign": sign,
                "offset": offset,
                "page_size": 50,
                "item_status": "NORMAL",
            },
        )
        if resp.status_code == 429:
            raise MarketplaceSyncError("rate_limited", "Shopee đang giới hạn tần suất.")
        if resp.status_code in (401, 403):
            raise MarketplaceSyncError("auth_expired", "Token Shopee không hợp lệ hoặc hết hạn.")
        data = resp.json()
        if data.get("error"):
            err_code = (
                "auth_expired" if "auth" in str(data["error"]).lower() else str(data["error"])
            )
            raise MarketplaceSyncError(err_code, str(data.get("message") or data["error"]))
        payload = data.get("response") or {}
        for entry in payload.get("item") or []:
            if isinstance(entry, dict) and entry.get("item_id") is not None:
                item_ids.append(str(entry["item_id"]))
        if not payload.get("has_next_page") or not payload.get("next_offset"):
            break
        offset = int(payload["next_offset"])

    if not item_ids:
        return [], []

    all_items: list[NormalizedItem] = []
    all_errors: list[str] = []
    info_path = "/api/v2/product/get_item_base_info"
    model_path = "/api/v2/product/get_model_list"
    for i in range(0, len(item_ids), 50):
        chunk = item_ids[i : i + 50]
        ts = int(time.time())
        sign = sign_shopee_shop(partner_id, info_path, ts, access_token, shop_id, partner_key)
        info_resp = await _request_with_backoff(
            http,
            "GET",
            f"{base}{info_path}",
            params={
                "partner_id": partner_id,
                "timestamp": ts,
                "access_token": access_token,
                "shop_id": shop_id,
                "sign": sign,
                "item_id_list": ",".join(chunk),
            },
        )
        if info_resp.status_code == 429:
            raise MarketplaceSyncError("rate_limited", "Shopee đang giới hạn tần suất.")
        info_json = info_resp.json()
        models_by_item: dict[str, list[dict[str, Any]]] = {}
        for raw_item in (info_json.get("response") or {}).get("item_list") or []:
            if isinstance(raw_item, dict) and raw_item.get("has_model"):
                iid = str(raw_item["item_id"])
                m_ts = int(time.time())
                m_sign = sign_shopee_shop(
                    partner_id, model_path, m_ts, access_token, shop_id, partner_key
                )
                m_resp = await _request_with_backoff(
                    http,
                    "GET",
                    f"{base}{model_path}",
                    params={
                        "partner_id": partner_id,
                        "timestamp": m_ts,
                        "access_token": access_token,
                        "shop_id": shop_id,
                        "sign": m_sign,
                        "item_id": iid,
                    },
                )
                if m_resp.status_code == 200:
                    models_by_item[iid] = (m_resp.json().get("response") or {}).get("model") or []
        mapped, errs = map_shopee_items(
            shop_id=shop_id, base_info_payload=info_json, models_by_item_id=models_by_item
        )
        all_items.extend(mapped)
        all_errors.extend(errs)
    return all_items, all_errors


async def _fetch_tiktok_items(
    http: httpx.AsyncClient,
    env: MarketplaceEnv,
    cfg: dict[str, Any],
    creds: dict[str, Any],
) -> tuple[list[NormalizedItem], list[str]]:
    base = TIKTOK_BASE_URLS[env]
    app_key = str(creds.get("app_key") or "")
    app_secret = str(creds.get("app_secret") or "")
    access_token = str(creds.get("access_token") or "")
    shop_cipher = str(cfg.get("shop_cipher") or "")
    if not (app_key and app_secret and access_token and shop_cipher):
        raise MarketplaceSyncError("misconfigured", "Thiếu thông tin xác thực TikTok Shop.")

    path = "/product/202309/products/search"
    all_items: list[NormalizedItem] = []
    all_errors: list[str] = []
    page_token: str | None = None
    while True:
        ts = int(time.time())
        params: dict[str, Any] = {
            "app_key": app_key,
            "timestamp": ts,
            "shop_cipher": shop_cipher,
            "page_size": 50,
        }
        if page_token:
            params["page_token"] = page_token
        raw_body = json.dumps({"status": "ACTIVATE"}, separators=(",", ":"))
        params["sign"] = sign_tiktok_v2(path, params, raw_body, app_secret)
        resp = await _request_with_backoff(
            http,
            "POST",
            f"{base}{path}",
            params=params,
            headers={
                "Content-Type": "application/json",
                "x-tts-access-token": access_token,
            },
            content=raw_body,
        )
        if resp.status_code == 429:
            raise MarketplaceSyncError("rate_limited", "TikTok Shop đang giới hạn tần suất.")
        if resp.status_code in (401, 403):
            raise MarketplaceSyncError("auth_expired", "Token TikTok không hợp lệ hoặc hết hạn.")
        body = resp.json()
        if int(body.get("code") or 0) != 0:
            code = int(body["code"])
            err_code = "auth_expired" if code in (105002, 105003, 36004004) else f"tiktok_{code}"
            raise MarketplaceSyncError(err_code, str(body.get("message") or err_code))
        mapped, errs = map_tiktok_items(search_payload=body)
        all_items.extend(mapped)
        all_errors.extend(errs)
        next_tok = (body.get("data") or {}).get("next_page_token")
        if not next_tok:
            break
        page_token = str(next_tok)
    return all_items, all_errors


async def sync_marketplace_source(
    factory: async_sessionmaker[AsyncSession],
    *,
    tenant_id: UUID,
    source: MarketplaceProvider,
    credentials_key: str,
    http: httpx.AsyncClient,
) -> tuple[str, SyncResult]:
    """Đồng bộ sản phẩm từ Shopee/TikTok (Sandbox hoặc Live) về `catalog_items`."""
    started = datetime.now(UTC)
    coordinator = TokenRefreshCoordinator(factory, credentials_key, http)
    try:
        env, cfg, creds = await coordinator.get_valid_context(tenant_id, source)
        fetcher = _fetch_shopee_items if source == "shopee" else _fetch_tiktok_items
        try:
            items, parse_errors = await fetcher(http, env, cfg, creds)
        except MarketplaceSyncError as exc:
            if exc.code == "auth_expired" and creds.get("refresh_token"):
                env, cfg, creds = await coordinator.get_valid_context(
                    tenant_id, source, force_refresh=True
                )
                items, parse_errors = await fetcher(http, env, cfg, creds)
            else:
                raise
    except MarketplaceSyncError as exc:
        failed = SyncResult(errors=[exc.code])
        async with factory() as s, s.begin():
            await record_sync_run(s, tenant_id, source, started, failed, failed=True)
            await _set_health_error(s, tenant_id, source, exc.code)
        return "failed", failed

    async with factory() as s, s.begin():
        result = await sync_catalog(s, tenant_id, source, items, full=True, errors=parse_errors)
        await record_sync_run(s, tenant_id, source, started, result)
        await _set_health_error(s, tenant_id, source, None)
    return ("partial" if result.errors else "ok"), result
