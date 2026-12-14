"""REST knowledge (thiết kế bước 2 §8.1): FAQ, tài liệu nhỏ, import + thử tìm catalog."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.modules.identity.domain.authorization import StaffActor, authorize
from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.modules.knowledge.application.mdm import (
    ConfigureMarketplaceSourceCommand,
    ConfigureMarketplaceSourceHandler,
    GetCatalogSourcesHandler,
    TriggerMarketplaceSyncCommand,
    TriggerMarketplaceSyncHandler,
    UpdateCatalogItemCommand,
    UpdateCatalogItemHandler,
)
from app.modules.knowledge.domain.catalog_csv import CatalogCsvError, parse_catalog_csv
from app.modules.knowledge.domain.marketplace import AuthMode, MarketplaceEnv, MarketplaceProvider
from app.modules.knowledge.domain.mdm import MANAGED_SOURCES
from app.modules.knowledge.domain.packs import (
    StarterPack,
    UnfilledPlaceholdersError,
    get_pack,
    load_packs,
    render_pack,
)
from app.modules.knowledge.domain.releases import render_knowledge
from app.modules.knowledge.domain.topics import TOPICS, effective_topics
from app.modules.knowledge.infrastructure import content, releases
from app.modules.knowledge.infrastructure.catalog import (
    SyncResult,
    get_catalog_item,
    import_catalog,
    record_sync_run,
    search_catalog,
)
from app.modules.knowledge.infrastructure.catalog_sync import (
    save_source_config,
    sync_sheets,
)
from app.modules.knowledge.infrastructure.sheets import (
    CELL_RANGE,
    SPREADSHEET_ID,
    service_account_email,
)
from app.shared.application.bll import ActorContext
from app.shared.presentation.http_errors import ApiError

MAX_CSV_BYTES = 2 * 1024 * 1024

router = APIRouter(prefix="/api/v1")


def _require(actor: StaffActor, action: str) -> UUID:
    if not authorize(actor, action, actor.tenant_id):
        raise ApiError(403, "forbidden", "Not allowed")
    return actor.tenant_id


# ---------- FAQ + tài liệu: cùng hình dạng, khác tên cột ----------

Topic = Literal[tuple(TOPICS)]  # type: ignore[valid-type]  # cùng danh sách với domain
# `topics`: bỏ trống = hệ thống đoán từ nội dung; gửi mảng (kể cả rỗng) = chủ shop chọn;
# PATCH với null = quay lại để hệ thống đoán.


class FaqIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[Topic] | None = None
    question: str = Field(min_length=1, max_length=500)
    answer: str = Field(min_length=1, max_length=4000)
    status: Literal["draft", "approved"] = "approved"


class FaqPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[Topic] | None = None
    question: str | None = Field(default=None, min_length=1, max_length=500)
    answer: str | None = Field(default=None, min_length=1, max_length=4000)
    status: Literal["draft", "approved", "archived"] | None = None


class DocIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[Topic] | None = None
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20000)
    status: Literal["draft", "approved"] = "approved"


class DocPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[Topic] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=20000)
    status: Literal["draft", "approved", "archived"] | None = None


def _register(kind: content.Kind, path: str, names: tuple[str, str], create_model, patch_model):
    a, b = names

    def as_json(e: content.Entry) -> dict:
        return {
            "id": str(e.id),
            a: e.first,
            b: e.second,
            "status": e.status,
            "topics": e.topics,  # null = hệ thống đoán
            "effective_topics": effective_topics(e.topics, f"{e.first} {e.second}"),
            "created_at": e.created_at.isoformat(),
            "updated_at": e.updated_at.isoformat(),
        }

    @router.get(path, name=f"list_{kind}")
    async def list_(request: Request, actor: CurrentStaff) -> dict:
        tenant_id = _require(actor, "knowledge.read")
        async with request.app.state.session_factory() as s:
            return {"items": [as_json(e) for e in await content.list_entries(s, kind, tenant_id)]}

    @router.post(path, dependencies=[Csrf], name=f"create_{kind}")
    async def create(body: create_model, request: Request, actor: CurrentStaff) -> JSONResponse:
        tenant_id = _require(actor, "knowledge.manage")
        try:
            async with request.app.state.session_factory() as s, s.begin():
                entry = await content.create_entry(
                    s, kind, tenant_id, getattr(body, a), getattr(body, b), body.status, body.topics
                )
                await releases.publish_from_tables(
                    s, tenant_id, reason="manual_edit", created_by=actor.user_id
                )
        except UnfilledPlaceholdersError as exc:
            raise ApiError(
                422,
                "unfilled_placeholders",
                f"Còn biến giữ chỗ chưa điền: {', '.join(exc.placeholders)}",
            ) from exc
        return JSONResponse(as_json(entry), status_code=201)

    @router.patch(path + "/{entry_id}", dependencies=[Csrf], name=f"update_{kind}")
    async def update(
        entry_id: UUID, body: patch_model, request: Request, actor: CurrentStaff
    ) -> dict:
        tenant_id = _require(actor, "knowledge.manage")
        try:
            async with request.app.state.session_factory() as s, s.begin():
                entry = await content.update_entry(
                    s,
                    kind,
                    tenant_id,
                    entry_id,
                    first=getattr(body, a),
                    second=getattr(body, b),
                    status=body.status,
                    topics=body.topics,
                    set_topics="topics" in body.model_fields_set,
                )
                if entry is not None:
                    await releases.publish_from_tables(
                        s, tenant_id, reason="manual_edit", created_by=actor.user_id
                    )
        except UnfilledPlaceholdersError as exc:
            raise ApiError(
                422,
                "unfilled_placeholders",
                f"Còn biến giữ chỗ chưa điền: {', '.join(exc.placeholders)}",
            ) from exc
        if entry is None:
            raise ApiError(404, "not_found", "Not found")
        return as_json(entry)

    @router.delete(
        path + "/{entry_id}", status_code=204, dependencies=[Csrf], name=f"archive_{kind}"
    )
    async def archive(entry_id: UUID, request: Request, actor: CurrentStaff) -> Response:
        # Lưu trữ thay vì xóa cứng: bản nháp cũ của agent vẫn trích nguồn tới id này.
        tenant_id = _require(actor, "knowledge.manage")
        async with request.app.state.session_factory() as s, s.begin():
            entry = await content.update_entry(
                s, kind, tenant_id, entry_id, first=None, second=None, status="archived"
            )
            if entry is not None:
                await releases.publish_from_tables(
                    s, tenant_id, reason="manual_edit", created_by=actor.user_id
                )
        if entry is None:
            raise ApiError(404, "not_found", "Not found")
        return Response(status_code=204)


_register("faq", "/knowledge/faqs", ("question", "answer"), FaqIn, FaqPatch)
_register("doc", "/knowledge/docs", ("title", "body"), DocIn, DocPatch)


# ---------- bản phát hành tri thức (thiết kế 05 L2) ----------


def _release_json(r: releases.KnowledgeRelease) -> dict:
    return {
        "id": str(r.id),
        "number": r.number,
        "reason": r.reason,
        "is_current": r.is_current,
        "faq_count": len(r.snapshot.faqs),
        "doc_count": len(r.snapshot.docs),
        "knowledge_hash": render_knowledge(r.snapshot).hash,
        "created_by": str(r.created_by) if r.created_by else None,
        "eval_run_id": str(r.eval_run_id) if r.eval_run_id else None,
        "eval_report": r.eval_report,
        "created_at": r.created_at.isoformat(),
    }


@router.get("/knowledge/releases")
async def list_knowledge_releases(request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.read")
    async with request.app.state.session_factory() as s:
        items = await releases.list_releases(s, tenant_id)
    return {"items": [_release_json(r) for r in items]}


@router.post("/knowledge/releases/{number}/restore", dependencies=[Csrf])
async def restore_knowledge_release(number: int, request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s, s.begin():
        restored = await releases.restore_release(s, tenant_id, number, restored_by=actor.user_id)
    if restored is None:
        raise ApiError(404, "not_found", "Release not found")
    return _release_json(restored)


# ---------- độ phủ + chỗ thiếu (§13.3) ----------


@router.get("/knowledge/coverage")
async def coverage(request: Request, actor: CurrentStaff) -> dict:
    """Mỗi chủ đề: đã có FAQ/tài liệu đã duyệt nào nói tới chưa."""
    tenant_id = _require(actor, "knowledge.read")
    sources: dict[str, list[dict]] = {t: [] for t in TOPICS}
    async with request.app.state.session_factory() as s:
        for kind in ("faq", "doc"):
            for e in await content.list_entries(s, kind, tenant_id):
                if e.status != "approved":
                    continue
                for t in effective_topics(e.topics, f"{e.first} {e.second}"):
                    sources[t].append({"type": kind, "id": str(e.id), "title": e.first})
    return {
        "items": [
            {"topic": t, "label": label, "covered": bool(sources[t]), "sources": sources[t]}
            for t, label in TOPICS.items()
        ]
    }


@router.get("/knowledge/gaps")
async def gaps(
    request: Request, actor: CurrentStaff, days: Annotated[int, Query(ge=1, le=90)] = 7
) -> dict:
    """Bot phải nhờ nhân viên vì thiếu nguồn: đếm theo chủ đề trong `days` ngày gần nhất."""
    tenant_id = _require(actor, "knowledge.read")
    async with request.app.state.session_factory() as s:
        rows = await content.list_knowledge_gaps(s, tenant_id, days)
        items = [
            {"topic": topic, "label": TOPICS.get(topic, "khác"), "count": n} for topic, n in rows
        ]
    return {"days": days, "items": items}


# ---------- gói kiến thức mẫu theo ngành hàng (Copy-on-Apply) ----------


class ApplyPackIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, Annotated[str, Field(max_length=500)]] = Field(default_factory=dict)
    selected_keys: list[str] | None = None


def _pack_json(pack: StarterPack) -> dict:
    return {
        "id": pack.id,
        "name": pack.name,
        "description": pack.description,
        "placeholders": [
            {"key": p.key, "label": p.label, "example": p.example} for p in pack.placeholders
        ],
        "faqs": [
            {
                "key": f.key,
                "question": f.question,
                "answer": f.answer,
                "topics": list(f.topics),
            }
            for f in pack.faqs
        ],
    }


def _faq_entry_json(e: content.Entry) -> dict:
    return {
        "id": str(e.id),
        "question": e.first,
        "answer": e.second,
        "status": e.status,
        "topics": e.topics,
        "effective_topics": effective_topics(e.topics, f"{e.first} {e.second}"),
        "created_at": e.created_at.isoformat(),
        "updated_at": e.updated_at.isoformat(),
    }


@router.get("/knowledge/packs")
async def list_starter_packs(actor: CurrentStaff) -> dict:
    _require(actor, "knowledge.read")
    return {"items": [_pack_json(p) for p in load_packs().values()]}


@router.post("/knowledge/packs/{pack_id}/apply", dependencies=[Csrf])
async def apply_starter_pack(
    pack_id: str, body: ApplyPackIn, request: Request, actor: CurrentStaff
) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    try:
        pack = get_pack(pack_id)
    except KeyError as exc:
        raise ApiError(404, "not_found", "Pack not found") from exc
    try:
        rendered = render_pack(pack, body.values, body.selected_keys)
    except ValueError as exc:
        raise ApiError(422, "invalid_selection", str(exc)) from exc
    async with request.app.state.session_factory() as s, s.begin():
        created, skipped = await content.apply_starter_pack_faqs(s, tenant_id, rendered)
    return {
        "pack_id": pack.id,
        "created": [_faq_entry_json(e) for e in created],
        "skipped": skipped,
    }


# ---------- catalog ----------


@router.post("/catalog/import", dependencies=[Csrf])
async def import_catalog_csv(request: Request, actor: CurrentStaff) -> dict:
    """Body là CSV thô (`text/csv`), tối đa 2 MB. Một lỗi bất kỳ ⇒ không ghi gì."""
    tenant_id = _require(actor, "knowledge.manage")
    if not request.headers.get("content-type", "").lower().startswith("text/csv"):
        raise ApiError(415, "unsupported_media_type", "text/csv required")
    length = request.headers.get("content-length")
    if length is None or not length.isdigit():
        raise ApiError(411, "length_required", "Content-Length required")
    if int(length) > MAX_CSV_BYTES:
        raise ApiError(413, "payload_too_large", "CSV larger than 2 MB")
    raw = await request.body()
    if len(raw) > MAX_CSV_BYTES:
        raise ApiError(413, "payload_too_large", "CSV larger than 2 MB")
    started = datetime.now(UTC)
    factory = request.app.state.session_factory
    try:
        items = parse_catalog_csv(raw.decode("utf-8"))
        async with factory() as s, s.begin():
            created, updated = await import_catalog(s, tenant_id, items)
            await record_sync_run(
                s, tenant_id, "csv", started, SyncResult(created=created, updated=updated)
            )
    except UnicodeDecodeError as exc:
        raise ApiError(422, "invalid_csv", "CSV must be UTF-8") from exc
    except CatalogCsvError as exc:
        async with factory() as s, s.begin():
            failed = SyncResult(errors=exc.errors)
            await record_sync_run(s, tenant_id, "csv", started, failed, failed=True)
        raise ApiError(422, "invalid_csv", "CSV has errors", details=exc.errors) from exc
    return {"items": len(items), "created": created, "updated": updated}


# ---------- nguồn catalog (§13.2) ----------


class SheetsSourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    spreadsheet_id: str = Field(pattern=SPREADSHEET_ID.pattern)
    range: str = Field(default="A:G", pattern=CELL_RANGE.pattern)


class MarketplaceSourceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    env: MarketplaceEnv = "sandbox"
    auth_mode: AuthMode = "in_house"
    shop_id: str = Field(min_length=1, max_length=128)
    shop_cipher: str | None = Field(default=None, max_length=256)
    partner_id: str | None = Field(default=None, max_length=128)
    partner_key: str | None = Field(default=None, max_length=512)
    app_key: str | None = Field(default=None, max_length=128)
    app_secret: str | None = Field(default=None, max_length=512)
    access_token: str | None = Field(default=None, max_length=2048)
    refresh_token: str | None = Field(default=None, max_length=2048)


class CatalogItemPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    price_vnd: int | None = Field(default=None, ge=0)


def _actor_context(request: Request, actor: StaffActor) -> ActorContext:
    return ActorContext.from_raw(
        tenant_id=actor.tenant_id,
        user_id=actor.user_id,
        role=actor.role,
        trace_id=getattr(request.state, "trace_id", None),
    )


def _run_json(run: dict) -> dict:
    return run | {k: run[k].isoformat() for k in ("started_at", "finished_at")}


@router.get("/catalog/sources")
async def list_sources(request: Request, actor: CurrentStaff) -> dict:
    """Cấu hình Sheets + Shopee/TikTok, trạng thái sức khỏe & lịch sử sync gần nhất."""
    ctx = _actor_context(request, actor)
    settings = request.app.state.settings
    async with request.app.state.session_factory() as s:
        res = await GetCatalogSourcesHandler(s, settings.channel_credentials_key).handle(ctx)
    return {
        # Chủ shop chia sẻ sheet (quyền xem) cho email này.
        "service_account_email": service_account_email(settings.google_service_account_json),
        "credentials_configured": bool((settings.channel_credentials_key or "").strip()),
        "sheets": res["sheets"],
        "shopee": res["shopee"],
        "tiktok": res["tiktok"],
        "health": res["health"],
        "runs": [_run_json(r) for r in res["runs"]],
    }


@router.put("/catalog/sources/sheets", dependencies=[Csrf])
async def put_sheets_source(body: SheetsSourceIn, request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    async with request.app.state.session_factory() as s, s.begin():
        await save_source_config(s, tenant_id, "sheets", body.model_dump())
    return body.model_dump()


@router.put("/catalog/sources/{provider}", dependencies=[Csrf])
async def put_marketplace_source(
    provider: MarketplaceProvider,
    body: MarketplaceSourceIn,
    request: Request,
    actor: CurrentStaff,
) -> dict:
    """Lưu cấu hình & mã hóa Fernet credentials cho Shopee / TikTok (Sandbox hoặc Live)."""
    ctx = _actor_context(request, actor)
    creds = {
        "partner_id": body.partner_id,
        "partner_key": body.partner_key,
        "app_key": body.app_key,
        "app_secret": body.app_secret,
        "access_token": body.access_token,
        "refresh_token": body.refresh_token,
    }
    async with request.app.state.session_factory() as s, s.begin():
        return await ConfigureMarketplaceSourceHandler(s).execute(
            ctx,
            ConfigureMarketplaceSourceCommand(
                provider=provider,
                env=body.env,
                auth_mode=body.auth_mode,
                shop_id=body.shop_id,
                shop_cipher=body.shop_cipher,
                credentials=creds,
                credentials_key=request.app.state.settings.channel_credentials_key,
            ),
        )


@router.post("/catalog/sources/sheets/sync", dependencies=[Csrf])
async def sync_sheets_now(request: Request, actor: CurrentStaff) -> dict:
    tenant_id = _require(actor, "knowledge.manage")
    async with httpx.AsyncClient() as http:
        status, result = await sync_sheets(
            request.app.state.session_factory,
            tenant_id,
            request.app.state.settings.google_service_account_json,
            http,
        )
    return {
        "status": status,
        "created": result.created,
        "updated": result.updated,
        "deactivated": result.deactivated,
        "errors": result.errors[:20],
    }


@router.post("/catalog/sources/{provider}/sync", dependencies=[Csrf])
async def sync_marketplace_now(
    provider: MarketplaceProvider, request: Request, actor: CurrentStaff
) -> dict:
    ctx = _actor_context(request, actor)
    async with httpx.AsyncClient() as http:
        status, result = await TriggerMarketplaceSyncHandler(
            request.app.state.session_factory, http
        ).execute(
            ctx,
            TriggerMarketplaceSyncCommand(
                provider=provider,
                credentials_key=request.app.state.settings.channel_credentials_key,
            ),
        )
    return {
        "status": status,
        "created": result.created,
        "updated": result.updated,
        "deactivated": result.deactivated,
        "errors": result.errors[:20],
    }


@router.get("/catalog/search")
async def search(
    request: Request,
    actor: CurrentStaff,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
) -> dict:
    """Thử tìm như tool `search_products` của agent."""
    tenant_id = _require(actor, "knowledge.read")
    async with request.app.state.session_factory() as s:
        items = await search_catalog(s, tenant_id, q, limit)
    return {
        "items": [
            {
                "id": str(i.id),
                "sku": i.sku,
                "name": i.name,
                "price_vnd": i.price_vnd,
                "variants": i.variants,
                "source": i.source,
                "editable": i.source not in MANAGED_SOURCES,
                "synced_at": i.synced_at.isoformat() if i.synced_at else None,
            }
            for i in items
        ]
    }


@router.get("/catalog/items/{item_id}")
async def get_item(item_id: UUID, request: Request, actor: CurrentStaff) -> dict:
    """Mở bản ghi sản phẩm mà một bản nháp trích làm nguồn (trace view)."""
    tenant_id = _require(actor, "knowledge.read")
    async with request.app.state.session_factory() as s:
        item = await get_catalog_item(s, tenant_id, item_id)
    if item is None:
        raise ApiError(404, "not_found", "Not found")
    return {
        "id": str(item.id),
        "sku": item.sku,
        "name": item.name,
        "description": item.description,
        "price_vnd": item.price_vnd,
        "variants": item.variants,
        "source": item.source,
        "editable": item.source not in MANAGED_SOURCES,
        "synced_at": item.synced_at.isoformat() if item.synced_at else None,
    }


@router.patch("/catalog/items/{item_id}", dependencies=[Csrf])
async def patch_item(
    item_id: UUID, body: CatalogItemPatchIn, request: Request, actor: CurrentStaff
) -> dict:
    """Sửa sản phẩm thủ công; chặn bởi `SourceOwnershipRule` nếu thuộc nguồn ngoài."""
    ctx = _actor_context(request, actor)
    async with request.app.state.session_factory() as s, s.begin():
        return await UpdateCatalogItemHandler(s).execute(
            ctx,
            UpdateCatalogItemCommand(
                item_id=item_id,
                name=body.name,
                price_vnd=body.price_vnd,
            ),
        )
