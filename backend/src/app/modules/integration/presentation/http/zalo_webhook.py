"""Webhook công khai cho Zalo OA (O5, ADR-0036).

Chỉ xác minh chữ ký MAC SHA-256 (`X-ZEvent-Signature`) → chuẩn hóa `NormalizedChannelEvent` →
gọi `ReceiveInboundMessage`. Không đặt logic nghiệp vụ và không bao giờ log body, token, secret.
"""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Header, Request

from app.modules.conversation.application.receive_inbound_message import ReceiveInboundMessage
from app.modules.conversation.infrastructure.unit_of_work import SqlConversationUnitOfWork
from app.modules.integration.domain.channel_event import NormalizedChannelEvent
from app.modules.integration.domain.normalization import InvalidInboundMessage, normalize_text
from app.modules.integration.domain.zalo import (
    extract_zalo_routing,
    parse_zalo_webhook,
    verify_zalo_signature,
)
from app.modules.integration.infrastructure.zalo import connections
from app.shared.application.errors import TransientDatabaseError
from app.shared.infrastructure.metrics import INBOUND_MESSAGES
from app.shared.presentation.http_errors import ApiError

router = APIRouter()


@router.post("/webhooks/zalo")
async def receive_zalo_webhook(
    request: Request,
    x_zevent_signature: Annotated[str | None, Header(alias="X-ZEvent-Signature")] = None,
) -> dict[str, Any]:
    """Nhận sự kiện webhook Zalo OA, kiểm chữ ký MAC theo `oa_id` và đưa vào pipeline."""
    if not x_zevent_signature:
        raise ApiError(403, "invalid_signature", "Missing webhook signature")

    raw_body = await request.body()
    try:
        payload = json.loads(raw_body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(400, "invalid_payload", "Invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise ApiError(400, "invalid_payload", "Webhook payload must be a JSON object")

    routing = extract_zalo_routing(payload)
    if routing is None:
        raise ApiError(400, "invalid_payload", "Missing Zalo routing fields")
    oa_id, app_id, timestamp = routing

    credentials_key = request.app.state.settings.channel_credentials_key
    if not credentials_key:
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    factory = request.app.state.session_factory
    async with factory() as s:
        conn = await connections.by_oa_id(s, oa_id, credentials_key)
    if (
        conn is None
        or conn.app_id != app_id
        or not verify_zalo_signature(
            conn.app_id, raw_body, timestamp, conn.oa_secret_key, x_zevent_signature
        )
    ):
        raise ApiError(403, "invalid_signature", "Invalid webhook signature")

    item = parse_zalo_webhook(payload)
    if item is None:
        return {"ok": True, "received": 0}

    try:
        clean_text = normalize_text(item.text)
    except InvalidInboundMessage as exc:
        INBOUND_MESSAGES.labels(result="rejected", reason="invalid_request").inc()
        raise ApiError(422, "invalid_request", str(exc)) from exc

    event = NormalizedChannelEvent(
        tenant_id=conn.tenant_id,
        channel_connection_id=conn.id,
        provider="zalo_oa",
        external_message_id=item.message_id,
        external_customer_id=item.sender_id,
        direction="inbound",
        message_type="text",
        text=clean_text,
        occurred_at=item.occurred_at,
        trace_id=request.state.trace_id,
    )

    use_case = ReceiveInboundMessage(lambda: SqlConversationUnitOfWork(factory))
    try:
        result = await use_case(event)
    except TransientDatabaseError as exc:
        raise ApiError(503, "busy", "Please retry", {"Retry-After": "1"}) from exc
    INBOUND_MESSAGES.labels(result="created" if result.created else "duplicate", reason="").inc()
    return {"ok": True, "received": 1}
