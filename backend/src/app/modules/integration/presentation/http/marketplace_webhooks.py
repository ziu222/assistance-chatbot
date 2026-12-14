"""Public webhooks for Shopee Seller Chat, TikTok Shop CS, and Pancake Bridge (Phase B7).

All endpoints strictly verify HMAC signatures against the **raw request bytes** prior to trusting
JSON fields, normalize into `NormalizedChannelEvent`, and invoke `ReceiveInboundMessage` for
idempotent ingestion while returning HTTP 200 promptly. Never logs secrets or message contents.
"""

from __future__ import annotations

import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request

from app.modules.conversation.application.receive_inbound_message import ReceiveInboundMessage
from app.modules.conversation.infrastructure.unit_of_work import SqlConversationUnitOfWork
from app.modules.integration.domain.channel_event import NormalizedChannelEvent
from app.modules.integration.domain.marketplace_chat import (
    MarketplaceChatInbound,
    extract_pancake_routing,
    extract_shopee_shop_id,
    extract_tiktok_shop_id,
    parse_pancake_webhook,
    parse_shopee_chat_webhook,
    parse_tiktok_chat_webhook,
    verify_pancake_webhook_signature,
    verify_shopee_webhook_signature,
    verify_tiktok_webhook_signature,
)
from app.modules.integration.domain.normalization import InvalidInboundMessage, normalize_text
from app.modules.integration.infrastructure.marketplace import connections as mkt_connections
from app.shared.application.errors import TransientDatabaseError
from app.shared.infrastructure.metrics import INBOUND_MESSAGES
from app.shared.infrastructure.rate_limit import hashed
from app.shared.presentation.http_errors import ApiError
from app.shared.presentation.rate_limit import enforce_rate_limit

WEBHOOK_PER_IP = 120
MAX_WEBHOOK_BODY_BYTES = 262_144  # 256 KB
router = APIRouter()


async def _read_bounded_body(request: Request, provider_tag: str) -> bytes:
    """Enforce per-IP rate limit and body size cap before reading/parsing untrusted webhook."""
    ip = hashed(request.client.host if request.client else "unknown")
    await enforce_rate_limit(
        request,
        f"mkt_wh:{provider_tag}:ip:{ip}",
        WEBHOOK_PER_IP,
        scope=f"marketplace_webhook_{provider_tag}_ip",
        fail_open=True,
    )
    raw_body = await request.body()
    if len(raw_body) > MAX_WEBHOOK_BODY_BYTES:
        raise ApiError(413, "payload_too_large", "Webhook body exceeds 256 KB limit")
    return raw_body


async def _ingest_marketplace_event(
    request: Request,
    conn: mkt_connections.MarketplaceChatConnection,
    item: MarketplaceChatInbound,
) -> dict[str, Any]:
    try:
        clean_text = normalize_text(item.text)
    except InvalidInboundMessage as exc:
        INBOUND_MESSAGES.labels(result="rejected", reason="invalid_request").inc()
        raise ApiError(422, "invalid_request", str(exc)) from exc

    event = NormalizedChannelEvent(
        tenant_id=conn.tenant_id,
        channel_connection_id=conn.id,
        provider=item.provider,
        external_message_id=item.message_id,
        external_customer_id=item.sender_id,
        direction="inbound",
        message_type="text",
        text=clean_text,
        occurred_at=item.occurred_at,
        trace_id=request.state.trace_id,
    )
    use_case = ReceiveInboundMessage(
        lambda: SqlConversationUnitOfWork(request.app.state.session_factory)
    )
    try:
        result = await use_case(event)
    except TransientDatabaseError as exc:
        raise ApiError(503, "busy", "Please retry", {"Retry-After": "1"}) from exc
    INBOUND_MESSAGES.labels(result="created" if result.created else "duplicate", reason="").inc()
    return {"ok": True, "received": 1, "duplicate": not result.created}


def _parse_json_object(raw_body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(400, "invalid_payload", "Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise ApiError(400, "invalid_payload", "Webhook payload must be a JSON object")
    return payload


@router.post("/webhooks/shopee")
async def receive_shopee_webhook(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> dict[str, Any]:
    """Receive Shopee Push v2 sellerchat webhook; verify HMAC-SHA256 on raw bytes."""
    raw_body = await _read_bounded_body(request, "shopee")
    if not authorization:
        raise ApiError(403, "invalid_signature", "Missing webhook signature")

    payload = _parse_json_object(raw_body)
    shop_id = extract_shopee_shop_id(payload)
    if not shop_id:
        raise ApiError(400, "invalid_payload", "Missing Shopee shop_id")

    credentials_key = request.app.state.settings.channel_credentials_key
    if not credentials_key:
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    async with request.app.state.session_factory() as s:
        conn = await mkt_connections.by_external_account(s, "shopee", shop_id, credentials_key)

    public_origin = request.app.state.settings.public_origin.rstrip("/")
    webhook_url = f"{public_origin}/webhooks/shopee"
    if conn is None or not verify_shopee_webhook_signature(
        webhook_url, raw_body, conn.signing_secret, authorization
    ):
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    item = parse_shopee_chat_webhook(payload)
    if item is None:
        return {"ok": True, "received": 0}
    return await _ingest_marketplace_event(request, conn, item)


@router.post("/webhooks/tiktok")
async def receive_tiktok_webhook(
    request: Request,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> dict[str, Any]:
    """Receive TikTok Shop CS webhook; verify HMAC-SHA256(app_secret, app_key + raw_body)."""
    raw_body = await _read_bounded_body(request, "tiktok")
    if not authorization:
        raise ApiError(403, "invalid_signature", "Missing webhook signature")

    payload = _parse_json_object(raw_body)
    shop_id = extract_tiktok_shop_id(payload)
    if not shop_id:
        raise ApiError(400, "invalid_payload", "Missing TikTok shop_id")

    credentials_key = request.app.state.settings.channel_credentials_key
    if not credentials_key:
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    async with request.app.state.session_factory() as s:
        conn = await mkt_connections.by_external_account(s, "tiktok", shop_id, credentials_key)

    if conn is None or not verify_tiktok_webhook_signature(
        conn.app_key, raw_body, conn.signing_secret, authorization
    ):
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    item = parse_tiktok_chat_webhook(payload)
    if item is None:
        return {"ok": True, "received": 0}
    return await _ingest_marketplace_event(request, conn, item)


@router.post("/webhooks/pancake")
async def receive_pancake_webhook(
    request: Request,
    x_pancake_signature: Annotated[str | None, Header(alias="X-Pancake-Signature")] = None,
    x_hub_signature_256: Annotated[str | None, Header(alias="X-Hub-Signature-256")] = None,
) -> dict[str, Any]:
    """Receive Pancake Aggregator webhook for Shopee/TikTok; verify raw-body HMAC-SHA256."""
    raw_body = await _read_bounded_body(request, "pancake")
    sig = x_pancake_signature or x_hub_signature_256
    if not sig:
        raise ApiError(403, "invalid_signature", "Missing webhook signature")

    payload = _parse_json_object(raw_body)
    routing = extract_pancake_routing(payload)
    if routing is None:
        raise ApiError(400, "invalid_payload", "Missing Pancake platform/page_id")
    provider, page_id = routing

    credentials_key = request.app.state.settings.channel_credentials_key
    if not credentials_key:
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    async with request.app.state.session_factory() as s:
        conn = await mkt_connections.by_external_account(s, provider, page_id, credentials_key)

    if conn is None or not verify_pancake_webhook_signature(raw_body, conn.signing_secret, sig):
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    item = parse_pancake_webhook(payload)
    if item is None:
        return {"ok": True, "received": 0}
    return await _ingest_marketplace_event(request, conn, item)
