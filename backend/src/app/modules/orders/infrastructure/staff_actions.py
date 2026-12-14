"""Nhân viên xử lý phiếu đặt hàng (thiết kế 03 §5.3–§5.4 & Phase B4 OMS Lite) và việc định kỳ.

Xác nhận/chuyển hướng/hủy đóng ticket đi kèm trong cùng transaction, khóa snapshot giá/tiền tệ/nguồn
và ghi `order_audit_events`. Danh sách che số điện thoại; chỉ trang chi tiết mới trả đầy đủ.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.conversation_policy.infrastructure.handoffs import transition
from app.modules.orders.domain.oms import (
    CatalogItemMeta,
    OrderActionKind,
    assert_mutable_order,
    evaluate_confirm,
    evaluate_redirect,
    is_item_stale,
)
from app.modules.orders.domain.order_flow import OrderFlowConfig, mask_phone, missing_fields, plan
from app.modules.orders.infrastructure.repository import OrderRequest, save_request
from app.shared.infrastructure.signals import record_signal

log = logging.getLogger(__name__)

# ponytail: hằng số chung cho mọi shop; thành cấu hình của tenant khi có shop cần khác.
COLLECTING_EXPIRES_H = 72
PURGE_CLOSED_DAYS = 30  # phiếu hủy / quá hạn
PURGE_CONFIRMED_DAYS = 180
CUSTOMER_FIELDS = ("name", "phone", "address", "delivery_time", "note")
OPEN = ("collecting", "ready")

_SELECT = """
    SELECT o.id, o.conversation_id, o.status, o.version, o.channel, o.items, o.subtotal_vnd,
           o.currency, o.payment_method, o.external_url, o.price_snapshot,
           o.customer_fields, o.unverified, o.missing_fields, o.staff_edited, o.opened_at,
           o.ready_at, o.closed_at, o.flow_release_id, o.destination, cu.display_name,
           t.currency AS tenant_currency
    FROM order_requests o
    JOIN tenants t ON t.id = o.tenant_id
    JOIN conversations c ON c.tenant_id = o.tenant_id AND c.id = o.conversation_id
    LEFT JOIN customers cu ON cu.tenant_id = c.tenant_id AND cu.id = c.customer_id
"""


def _json(r: Any, *, full: bool) -> dict:
    customer = dict(r.customer_fields)
    if not full and "phone" in customer:
        customer["phone"] = mask_phone(customer["phone"])
    return {
        "id": str(r.id),
        "conversation_id": str(r.conversation_id),
        "status": r.status,
        "version": int(getattr(r, "version", 1) or 1),
        "channel": r.channel,
        "destination": r.destination,
        "currency": getattr(r, "currency", None) or getattr(r, "tenant_currency", None) or "VND",
        "payment_method": getattr(r, "payment_method", None),
        "external_url": getattr(r, "external_url", None),
        "price_snapshot": getattr(r, "price_snapshot", None),
        "customer_name": r.display_name,
        "items": [
            {
                k: i.get(k)
                for k in (
                    "catalog_item_id",
                    "sku",
                    "name",
                    "variant",
                    "quantity",
                    "unit_price_vnd",
                    "url",
                )
                if k in i or k in ("sku", "name", "variant", "quantity", "unit_price_vnd")
            }
            for i in r.items
        ],
        "subtotal_vnd": r.subtotal_vnd,  # tạm tính, chưa gồm phí ship
        "customer": customer,
        "unverified": list(r.unverified),
        "missing": list(r.missing_fields),
        "staff_edited": list(r.staff_edited),
        "opened_at": r.opened_at.isoformat(),
        "ready_at": r.ready_at.isoformat() if r.ready_at else None,
        "closed_at": r.closed_at.isoformat() if r.closed_at else None,
    }


async def list_requests(
    s: AsyncSession,
    tenant_id: UUID,
    statuses: list[str],
    *,
    conversation_id: UUID | None = None,
) -> list[dict]:
    # ponytail: tối đa 100 phiếu một trang; thêm cursor khi shop có hàng đợi dài hơn.
    where = "WHERE o.tenant_id = :t AND o.status = ANY(:st)"
    params: dict[str, Any] = {"t": tenant_id, "st": statuses}
    if conversation_id is not None:
        where += " AND o.conversation_id = :c"
        params["c"] = conversation_id
    rows = await s.execute(
        text(
            _SELECT
            + where
            + " ORDER BY (o.status = 'ready') DESC, COALESCE(o.ready_at, o.opened_at) LIMIT 100"
        ),
        params,
    )
    return [_json(r, full=False) for r in rows]


async def _row(s: AsyncSession, tenant_id: UUID, request_id: UUID, *, lock: bool = False):
    return (
        await s.execute(
            text(
                _SELECT
                + "WHERE o.tenant_id = :t AND o.id = :id"
                + (" FOR UPDATE OF o" if lock else "")
            ),
            {"t": tenant_id, "id": request_id},
        )
    ).first()


async def _catalog_meta_map(
    s: AsyncSession, tenant_id: UUID, items: list[dict[str, Any]]
) -> tuple[dict[str, CatalogItemMeta], dict[str, list[dict[str, Any]]]]:
    ids = list(
        dict.fromkeys(
            str(raw.get("catalog_item_id")) for raw in items if raw.get("catalog_item_id")
        )
    )
    if not ids:
        return {}, {}
    rows = (
        await s.execute(
            text(
                "SELECT id::text AS id, source, external_id, synced_at, active, "
                "price_vnd, variants "
                "FROM catalog_items WHERE tenant_id = :t AND id::text = ANY(:ids)"
            ),
            {"t": tenant_id, "ids": ids},
        )
    ).all()
    meta: dict[str, CatalogItemMeta] = {}
    variants_by_id: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        meta[row.id] = CatalogItemMeta(
            source=str(row.source),
            external_id=row.external_id,
            synced_at=row.synced_at,
            active=bool(row.active),
            current_price_minor=int(row.price_vnd),
        )
        variants_by_id[row.id] = list(row.variants or [])
    return meta, variants_by_id


async def _append_audit_event(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    order_request_id: UUID,
    actor_id: UUID | None,
    action: OrderActionKind,
    from_status: str,
    to_status: str,
    payload: dict[str, Any],
) -> None:
    await s.execute(
        text(
            "INSERT INTO order_audit_events "
            "(id, tenant_id, order_request_id, actor_id, action, from_status, to_status, payload) "
            "VALUES (:id, :t, :oid, :uid, :act, :fs, :ts, CAST(:p AS jsonb))"
        ),
        {
            "id": uuid4(),
            "t": tenant_id,
            "oid": order_request_id,
            "uid": actor_id,
            "act": action,
            "fs": from_status,
            "ts": to_status,
            "p": json.dumps(payload, ensure_ascii=False),
        },
    )


async def _list_audit_events(
    s: AsyncSession, tenant_id: UUID, order_request_id: UUID
) -> list[dict[str, Any]]:
    rows = (
        await s.execute(
            text(
                "SELECT id, actor_id, action, from_status, to_status, payload, created_at "
                "FROM order_audit_events "
                "WHERE tenant_id = :t AND order_request_id = :oid "
                "ORDER BY created_at DESC LIMIT 20"
            ),
            {"t": tenant_id, "oid": order_request_id},
        )
    ).all()
    return [
        {
            "id": str(r.id),
            "actor_id": str(r.actor_id) if r.actor_id else None,
            "action": r.action,
            "from_status": r.from_status,
            "to_status": r.to_status,
            "payload": dict(r.payload or {}),
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


async def get_request(s: AsyncSession, tenant_id: UUID, request_id: UUID) -> dict | None:
    """Chi tiết đầy đủ, kèm tồn kho/nguồn HIỆN TẠI và lịch sử kiểm toán."""
    r = await _row(s, tenant_id, request_id)
    if r is None:
        return None
    out = _json(r, full=True)
    now = datetime.now(UTC)
    meta_by_id, variants_by_id = await _catalog_meta_map(s, tenant_id, list(r.items))
    for item, raw in zip(out["items"], r.items, strict=True):
        cid = str(raw.get("catalog_item_id") or "")
        meta = meta_by_id.get(cid)
        stock = variants_by_id.get(cid) if meta and meta.active else None
        label = item.get("variant")
        match = [
            v
            for v in stock or []
            if " ".join(str(x) for x in (v.get("size"), v.get("color")) if x) == label
        ]
        item["stock_now"] = match[0].get("stock") if match else (None if stock is None else 0)
        item["catalog_source"] = meta.source if meta else raw.get("catalog_source")
        item["external_id"] = meta.external_id if meta else raw.get("external_id")
        item["catalog_synced_at"] = meta.synced_at.isoformat() if meta and meta.synced_at else None
        item["stale"] = is_item_stale(meta, now)
    out["audit_events"] = await _list_audit_events(s, tenant_id, request_id)
    return out


async def _config(s: AsyncSession, tenant_id: UUID, release_id: UUID) -> OrderFlowConfig:
    raw = (
        await s.execute(
            text("SELECT config FROM order_flow_releases WHERE tenant_id = :t AND id = :id"),
            {"t": tenant_id, "id": release_id},
        )
    ).scalar_one()
    return OrderFlowConfig.model_validate(raw)


async def edit_request(
    s: AsyncSession,
    tenant_id: UUID,
    request_id: UUID,
    *,
    customer: dict[str, str | None],
    quantity: int | None,
    variant: str | None,
    actor_id: UUID | None = None,
    expected_version: int | None = None,
) -> dict | None:
    """Nhân viên sửa phiếu đang mở. Trường đã sửa thành "đã xác minh" và được ghi lại để học."""
    r = await _row(s, tenant_id, request_id, lock=True)
    if r is None:
        return None
    assert_mutable_order(
        current_status=r.status,
        current_version=int(r.version),
        expected_version=expected_version,
    )
    items = [dict(i) for i in r.items]
    edited = set(r.staff_edited)
    changed_fields: list[str] = []
    cust = dict(r.customer_fields)
    for f, value in customer.items():
        if value:
            cust[f] = value
        else:
            cust.pop(f, None)
        edited.add(f)
        changed_fields.append(f)
    if items and quantity is not None:
        items[0]["quantity"] = quantity
        edited.add("quantity")
        changed_fields.append("quantity")
    if items and variant is not None:
        items[0]["variant"] = variant
        edited.add("variant")
        changed_fields.append("variant")
    cfg = await _config(s, tenant_id, r.flow_release_id)
    required, destination, _ = plan(cfg, r.channel, items)
    req = OrderRequest(
        id=r.id,
        status=r.status,
        items=items,
        customer=cust,
        unverified=sorted(set(r.unverified) - edited),
        missing=missing_fields(required, items, cust),
        destination=destination,
    )
    await save_request(
        s,
        tenant_id,
        r.conversation_id,
        flow_release_id=r.flow_release_id,
        channel=r.channel,
        req=req,
    )
    await s.execute(
        text("UPDATE order_requests SET staff_edited = :e WHERE tenant_id = :t AND id = :id"),
        {"e": sorted(edited), "t": tenant_id, "id": r.id},
    )
    await _append_audit_event(
        s,
        tenant_id=tenant_id,
        order_request_id=r.id,
        actor_id=actor_id,
        action="edited",
        from_status=r.status,
        to_status=req.status,
        payload={"changed_fields": sorted(set(changed_fields))},
    )
    return await get_request(s, tenant_id, r.id)


async def _resolve_order_handoff_and_emit(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    request_id: UUID,
    conversation_id: UUID,
    user_id: UUID,
    channel: str,
    customer_fields: dict[str, Any] | None,
    staff_edited: list[str],
    unverified: list[str],
    missing_fields_list: list[str],
    status: str,
    extra_signal: dict[str, Any] | None = None,
) -> None:
    handoff_id = (
        await s.execute(
            text(
                "SELECT id FROM handoff_requests WHERE tenant_id = :t AND order_request_id = :o "
                "AND status IN ('open','claimed')"
            ),
            {"t": tenant_id, "o": request_id},
        )
    ).scalar_one_or_none()
    if handoff_id is not None:
        await transition(s, tenant_id, handoff_id, "resolve", user_id)
    await s.execute(
        text(
            "INSERT INTO outbox_events (tenant_id, aggregate_type, aggregate_id, event_type, "
            "payload) VALUES (:t, 'conversation', :c, 'order_request.updated', CAST(:p AS jsonb))"
        ),
        {
            "t": tenant_id,
            "c": conversation_id,
            "p": json.dumps(
                {
                    "v": 1,
                    "event_type": "order_request.updated",
                    "tenant_id": str(tenant_id),
                    "conversation_id": str(conversation_id),
                    "order_request_id": str(request_id),
                    "status": status,
                }
            ),
        },
    )
    # Đã chiếu: tên trường, không giá trị (§4.3). Nguồn cho gợi ý chỉnh quy trình ở bước 4.
    filled_fields = sorted(k for k, v in (customer_fields or {}).items() if v)
    signal_payload: dict[str, Any] = {
        "order_request_id": str(request_id),
        "channel": channel,
        "filled_fields": filled_fields,
        "staff_edited": list(staff_edited),
        "unverified_left": list(unverified),
        "missing_at_close": list(missing_fields_list),
    }
    if extra_signal:
        signal_payload.update(extra_signal)
    await record_signal(
        s,
        tenant_id,
        conversation_id,
        f"order_{status}",
        signal_payload,
    )


async def confirm_request(
    s: AsyncSession,
    tenant_id: UUID,
    request_id: UUID,
    user_id: UUID,
    *,
    expected_version: int | None = None,
    payment_method: str | None = None,
    staff_note: str | None = None,
    allow_stale: bool = False,
) -> dict | None:
    """Xác nhận đơn trực tiếp (B4): kiểm version + payment + khóa snapshot giá/nguồn."""
    r = await _row(s, tenant_id, request_id, lock=True)
    if r is None:
        return None
    cfg = await _config(s, tenant_id, r.flow_release_id)
    meta_by_id, _ = await _catalog_meta_map(s, tenant_id, list(r.items))
    now = datetime.now(UTC)
    snapshot = evaluate_confirm(
        current_status=r.status,
        current_version=int(r.version),
        expected_version=expected_version,
        destination=r.destination,
        items=list(r.items),
        catalog_meta_by_id=meta_by_id,
        currency=r.tenant_currency or r.currency,
        payment_method=payment_method,  # type: ignore[arg-type]
        allowed_payment_methods=cfg.payment_methods,
        allow_stale=allow_stale,
        now=now,
    )
    await s.execute(
        text(
            "UPDATE order_requests SET status = 'confirmed', version = version + 1, "
            "currency = :cur, payment_method = :pm, price_snapshot = CAST(:snap AS jsonb), "
            "closed_at = now(), updated_at = now(), confirmed_by = CAST(:u AS uuid) "
            "WHERE tenant_id = :t AND id = :id"
        ),
        {
            "cur": snapshot.currency,
            "pm": snapshot.payment_method,
            "snap": json.dumps(snapshot.to_dict(), ensure_ascii=False),
            "u": user_id,
            "t": tenant_id,
            "id": request_id,
        },
    )
    await _append_audit_event(
        s,
        tenant_id=tenant_id,
        order_request_id=request_id,
        actor_id=user_id,
        action="confirmed",
        from_status=r.status,
        to_status="confirmed",
        payload={
            "currency": snapshot.currency,
            "subtotal_minor": snapshot.subtotal_minor,
            "payment_method": snapshot.payment_method,
            "has_stale_item": snapshot.has_stale_item,
            "staff_note": staff_note,
        },
    )
    await _resolve_order_handoff_and_emit(
        s,
        tenant_id=tenant_id,
        request_id=request_id,
        conversation_id=r.conversation_id,
        user_id=user_id,
        channel=r.channel,
        customer_fields=r.customer_fields,
        staff_edited=list(r.staff_edited),
        unverified=list(r.unverified),
        missing_fields_list=list(r.missing_fields),
        status="confirmed",
        extra_signal={"currency": snapshot.currency, "subtotal_minor": snapshot.subtotal_minor},
    )
    return await get_request(s, tenant_id, request_id)


async def redirect_external_request(
    s: AsyncSession,
    tenant_id: UUID,
    request_id: UUID,
    user_id: UUID,
    *,
    external_url: str | None = None,
    expected_version: int | None = None,
    staff_note: str | None = None,
) -> dict | None:
    """Đóng phiếu theo hướng chuyển khách sang sàn / checkout ngoài (`redirected_external`)."""
    r = await _row(s, tenant_id, request_id, lock=True)
    if r is None:
        return None
    meta_by_id, _ = await _catalog_meta_map(s, tenant_id, list(r.items))
    now = datetime.now(UTC)
    validated_url, snapshot = evaluate_redirect(
        current_status=r.status,
        current_version=int(r.version),
        expected_version=expected_version,
        destination=r.destination,
        external_url=external_url,
        items=list(r.items),
        catalog_meta_by_id=meta_by_id,
        currency=r.tenant_currency or r.currency,
        now=now,
    )
    await s.execute(
        text(
            "UPDATE order_requests SET status = 'redirected_external', version = version + 1, "
            "currency = :cur, payment_method = 'external', external_url = :url, "
            "price_snapshot = CAST(:snap AS jsonb), closed_at = now(), updated_at = now(), "
            "confirmed_by = CAST(:u AS uuid) "
            "WHERE tenant_id = :t AND id = :id"
        ),
        {
            "cur": snapshot.currency,
            "url": validated_url,
            "snap": json.dumps(snapshot.to_dict(), ensure_ascii=False),
            "u": user_id,
            "t": tenant_id,
            "id": request_id,
        },
    )
    await _append_audit_event(
        s,
        tenant_id=tenant_id,
        order_request_id=request_id,
        actor_id=user_id,
        action="redirected_external",
        from_status=r.status,
        to_status="redirected_external",
        payload={
            "destination": r.destination,
            "external_url": validated_url,
            "currency": snapshot.currency,
            "subtotal_minor": snapshot.subtotal_minor,
            "staff_note": staff_note,
        },
    )
    await _resolve_order_handoff_and_emit(
        s,
        tenant_id=tenant_id,
        request_id=request_id,
        conversation_id=r.conversation_id,
        user_id=user_id,
        channel=r.channel,
        customer_fields=r.customer_fields,
        staff_edited=list(r.staff_edited),
        unverified=list(r.unverified),
        missing_fields_list=list(r.missing_fields),
        status="redirected_external",
        extra_signal={"destination": r.destination},
    )
    return await get_request(s, tenant_id, request_id)


async def cancel_request(
    s: AsyncSession,
    tenant_id: UUID,
    request_id: UUID,
    user_id: UUID,
    *,
    expected_version: int | None = None,
    reason: str | None = None,
) -> bool:
    """Hủy phiếu đang mở (kiểm version lạc quan + ghi audit)."""
    r = await _row(s, tenant_id, request_id, lock=True)
    if r is None:
        return False
    assert_mutable_order(
        current_status=r.status,
        current_version=int(r.version),
        expected_version=expected_version,
    )
    await s.execute(
        text(
            "UPDATE order_requests SET status = 'cancelled', version = version + 1, "
            "closed_at = now(), updated_at = now() "
            "WHERE tenant_id = :t AND id = :id"
        ),
        {"t": tenant_id, "id": request_id},
    )
    await _append_audit_event(
        s,
        tenant_id=tenant_id,
        order_request_id=request_id,
        actor_id=user_id,
        action="cancelled",
        from_status=r.status,
        to_status="cancelled",
        payload={"reason": reason},
    )
    await _resolve_order_handoff_and_emit(
        s,
        tenant_id=tenant_id,
        request_id=request_id,
        conversation_id=r.conversation_id,
        user_id=user_id,
        channel=r.channel,
        customer_fields=r.customer_fields,
        staff_edited=list(r.staff_edited),
        unverified=list(r.unverified),
        missing_fields_list=list(r.missing_fields),
        status="cancelled",
    )
    return True


async def close_request(
    s: AsyncSession, tenant_id: UUID, request_id: UUID, action: str, user_id: UUID
) -> bool:
    """Wrapper tương thích cho `confirm` hoặc `cancel`."""
    if action == "confirm":
        return (await confirm_request(s, tenant_id, request_id, user_id)) is not None
    if action == "cancel":
        return await cancel_request(s, tenant_id, request_id, user_id)
    raise ValueError(f"Unsupported order action: {action!r}")


async def expire_and_purge(s: AsyncSession) -> dict[str, int]:
    """Việc định kỳ cho mọi tenant: phiếu bỏ dở quá hạn ⇒ `expired`; xóa dữ liệu cá nhân quá hạn."""
    expired = (
        await s.execute(
            text(
                "UPDATE order_requests SET status = 'expired', version = version + 1, "
                "closed_at = now(), updated_at = now() "
                # Phiếu đã gửi link: khách tự đặt trên trang đó, không ai xác nhận ở Atlas.
                "WHERE (status = 'collecting' OR (status = 'ready' "
                "AND destination <> 'staff_confirms')) "
                "AND updated_at < now() - make_interval(hours => :h)"
            ),
            {"h": COLLECTING_EXPIRES_H},
        )
    ).rowcount
    purged = (
        await s.execute(
            text(
                "UPDATE order_requests SET customer_fields = '{}', unverified = '{}', "
                "pii_purged_at = now() WHERE pii_purged_at IS NULL AND ("
                "(status IN ('cancelled','expired') "
                "AND closed_at < now() - make_interval(days => :c)) "
                "OR (status IN ('confirmed','redirected_external') "
                "AND closed_at < now() - make_interval(days => :k)))"
            ),
            {"c": PURGE_CLOSED_DAYS, "k": PURGE_CONFIRMED_DAYS},
        )
    ).rowcount
    return {"expired": expired, "purged": purged}


async def run_order_maintenance(
    factory: async_sessionmaker[AsyncSession], stop: asyncio.Event, tick_s: float = 600.0
) -> None:
    while not stop.is_set():
        try:
            async with factory() as s, s.begin():
                done = await expire_and_purge(s)
            if any(done.values()):
                log.info("order maintenance", extra=done)
        except Exception:
            log.exception("order maintenance tick failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=tick_s)
