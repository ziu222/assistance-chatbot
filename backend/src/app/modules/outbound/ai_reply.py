"""Cổng gửi tin AI duy nhất (thiết kế 06 A1, ADR-0033, ADR-0039).

Chỉ file này được ghi `messages.sender_type = 'bot'` (kèm `draft_id`). `agent_runtime` không bao
giờ import module `outbound` (được khóa bằng `test_architecture.py`).

Mọi lần gửi đều khóa `FOR UPDATE` trên hàng `conversations`, kiểm lại ngay dưới khóa:
- tin đã gửi trước đó chưa (idempotent theo `ai:<draft_id>`),
- công tắc / ý định còn bật không (qua `recheck` nếu caller truyền vào),
- `handling = 'bot'` và hội thoại đang `open`,
- không có tin khách mới hơn `based_on_sequence` và nhân viên chưa trả lời sau đó,
- chưa vượt `max_bot_streak` tin bot liên tiếp,
- kênh được phép gửi.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.conversation.application.receive_inbound_message import (
    EVENT_SCHEMA_VERSION,
    PREVIEW_LENGTH,
)
from app.modules.outbound.domain.channels import capabilities_for, check_channel_send
from app.modules.outbound.domain.gate import (
    AI_SEND_PROVIDERS,
    DEFAULT_MAX_BOT_STREAK,
    MARKETPLACE_PROVIDERS,
    channel_autopilot_cap,
)
from app.modules.outbound.infrastructure.deliveries import enqueue_delivery

RecheckFn = Callable[[AsyncSession], Awaitable[str | None]]


@dataclass(frozen=True)
class SendAiResult:
    sent: bool
    blocked_reason: str | None = None
    duplicate: bool = False
    message_id: UUID | None = None
    sequence: int | None = None


async def send_ai_reply(
    s: AsyncSession,
    *,
    tenant_id: UUID,
    conversation_id: UUID,
    draft_id: UUID,
    run_id: UUID,
    based_on_sequence: int,
    content: str,
    max_bot_streak: int = DEFAULT_MAX_BOT_STREAK,
    channel_allowed: bool = True,
    allow_marketplace_autopilot: bool = False,
    marketplace_adapter_ready: bool = False,
    recheck: RecheckFn | None = None,
) -> SendAiResult:
    """Khóa hội thoại, kiểm lại mọi điều kiện tranh chấp rồi ghi tin `bot` + outbox.

    Chạy trong transaction của người gọi. Idempotent theo `external_message_id = ai:<draft_id>`:
    worker chạy lại không bao giờ gửi hai lần.
    """
    conv = (
        await s.execute(
            text(
                "SELECT c.channel_connection_id, c.customer_id, c.status, c.handling, "
                "       c.last_sequence, cc.provider, cc.config, ci.scoped_external_id "
                "FROM conversations c "
                "JOIN channel_connections cc "
                "  ON cc.tenant_id = c.tenant_id AND cc.id = c.channel_connection_id "
                "LEFT JOIN channel_identities ci "
                "  ON ci.tenant_id = c.tenant_id AND ci.customer_id = c.customer_id "
                " AND ci.channel_connection_id = c.channel_connection_id "
                "WHERE c.tenant_id = :t AND c.id = :c "
                "FOR UPDATE OF c"
            ),
            {"t": tenant_id, "c": conversation_id},
        )
    ).first()
    if conv is None:
        return SendAiResult(sent=False, blocked_reason="handling")

    (
        connection_id,
        customer_id,
        status,
        handling,
        last_sequence,
        provider,
        cc_config,
        visitor_id,
    ) = conv
    ext_id = f"ai:{draft_id}"

    # 1. Idempotent trước tiên: nếu worker chạy lại cho nháp đã gửi thì không gửi thêm.
    existing = (
        await s.execute(
            text(
                "SELECT id, sequence FROM messages "
                "WHERE tenant_id = :t AND channel_connection_id = :conn "
                "  AND external_message_id = :ext"
            ),
            {"t": tenant_id, "conn": connection_id, "ext": ext_id},
        )
    ).first()
    if existing is not None:
        return SendAiResult(
            sent=False, duplicate=True, message_id=existing.id, sequence=existing.sequence
        )

    # 2. Kiểm lại công tắc / trạng thái ý định ngay dưới khóa hội thoại (chặn tranh chấp).
    if recheck is not None:
        reason = await recheck(s)
        if reason is not None:
            return SendAiResult(sent=False, blocked_reason=reason)

    # 3. Kiểm lại handling và trạng thái hội thoại dưới khóa.
    if handling != "bot" or status != "open":
        return SendAiResult(sent=False, blocked_reason="handling")

    # 4. Kiểm lại tin mới của khách và việc nhân viên đã trả lời hay chưa dưới khóa.
    cust_row = (
        await s.execute(
            text(
                "SELECT coalesce(max(sequence), 0) AS max_seq, max(occurred_at) AS last_at "
                "FROM messages "
                "WHERE tenant_id = :t AND conversation_id = :c AND sender_type = 'customer'"
            ),
            {"t": tenant_id, "c": conversation_id},
        )
    ).one()
    latest_customer_seq, latest_customer_at = cust_row.max_seq, cust_row.last_at
    if based_on_sequence <= 0 or latest_customer_seq > based_on_sequence:
        return SendAiResult(sent=False, blocked_reason="stale")

    human_after = (
        await s.execute(
            text(
                "SELECT 1 FROM messages "
                "WHERE tenant_id = :t AND conversation_id = :c "
                "  AND sender_type = 'human' AND sequence > :seq LIMIT 1"
            ),
            {"t": tenant_id, "c": conversation_id, "seq": based_on_sequence},
        )
    ).first()
    if human_after is not None:
        return SendAiResult(sent=False, blocked_reason="stale")

    # 5. Kiểm số tin bot liên tiếp kể từ tin khách cuối cùng (và tổng tin phản hồi cho adapter).
    streak_row = (
        await s.execute(
            text(
                "SELECT "
                "  count(*) FILTER (WHERE sender_type = 'bot') AS bot_streak, "
                "  count(*) FILTER (WHERE direction = 'outbound') AS outbound_since "
                "FROM messages "
                "WHERE tenant_id = :t AND conversation_id = :c AND sequence > :last_cust"
            ),
            {"t": tenant_id, "c": conversation_id, "last_cust": latest_customer_seq},
        )
    ).one()
    if streak_row.bot_streak >= max_bot_streak:
        return SendAiResult(sent=False, blocked_reason="bot_streak")

    # 6. Kiểm ChannelAutopilotCap + adapter kênh (Messenger 24h, Zalo OA, Sàn).
    now = datetime.now(UTC)
    cfg_dict = cc_config if isinstance(cc_config, dict) else {}
    effective_adapter_ready = marketplace_adapter_ready or bool(
        cfg_dict.get("chat_adapter_enabled")
    )
    cap = channel_autopilot_cap(
        provider,
        allow_marketplace_autopilot=allow_marketplace_autopilot,
        marketplace_adapter_ready=effective_adapter_ready,
    )
    if provider in MARKETPLACE_PROVIDERS and cap.max_mode != "autopilot":
        return SendAiResult(sent=False, blocked_reason="channel_capped_to_learning")

    caps = capabilities_for(provider)
    recent_replies: list[tuple[str, datetime]] = []
    if caps is not None and caps.dedup_window is not None:
        recent_rows = (
            await s.execute(
                text(
                    "SELECT content, occurred_at FROM messages "
                    "WHERE tenant_id = :t AND conversation_id = :c "
                    "  AND direction = 'outbound' AND content IS NOT NULL "
                    "  AND occurred_at >= :since "
                    "ORDER BY occurred_at DESC LIMIT 50"
                ),
                {"t": tenant_id, "c": conversation_id, "since": now - caps.dedup_window},
            )
        ).all()
        recent_replies = [(r.content, r.occurred_at) for r in recent_rows]

    channel_decision = check_channel_send(
        provider,
        last_customer_at=latest_customer_at,
        now=now,
        replies_since_customer=streak_row.outbound_since,
        config=cc_config if isinstance(cc_config, dict) else None,
        text_length=len(content),
        text=content,
        recent_replies=recent_replies,
    )
    if channel_decision.reason in ("disallowed_external_link", "duplicate_reply_24h"):
        return SendAiResult(sent=False, blocked_reason=channel_decision.reason)
    if provider in MARKETPLACE_PROVIDERS:
        if not channel_allowed or not channel_decision.allowed:
            return SendAiResult(sent=False, blocked_reason="channel")
    elif provider not in AI_SEND_PROVIDERS or not channel_allowed or not channel_decision.allowed:
        return SendAiResult(sent=False, blocked_reason="channel")

    sequence, message_id = last_sequence + 1, uuid4()
    inserted = (
        await s.execute(
            text(
                "INSERT INTO messages (id, tenant_id, channel_connection_id, conversation_id, "
                "external_message_id, direction, sender_type, sender_ref, content, status, "
                "sequence, occurred_at, draft_id) "
                "VALUES (:id, :t, :conn, :c, :ext, 'outbound', 'bot', :ref, :content, 'sent', "
                ":seq, :at, :draft_id) "
                "ON CONFLICT ON CONSTRAINT uq_message_idempotency DO NOTHING RETURNING id"
            ),
            {
                "id": message_id,
                "t": tenant_id,
                "conn": connection_id,
                "c": conversation_id,
                "ext": ext_id,
                "ref": f"ai:{run_id}",
                "content": content,
                "seq": sequence,
                "at": now,
                "draft_id": draft_id,
            },
        )
    ).first()
    if inserted is None:
        return SendAiResult(sent=False, duplicate=True)

    # Không đổi `handling`, không tăng `unread_count`: đây là tin bot, không phải tin nhân viên.
    await s.execute(
        text(
            "UPDATE conversations SET last_sequence = :seq, last_message_at = :at, "
            "last_message_preview = :p, version = version + 1, updated_at = now() "
            "WHERE tenant_id = :t AND id = :c"
        ),
        {
            "seq": sequence,
            "at": now,
            "p": content[:PREVIEW_LENGTH],
            "t": tenant_id,
            "c": conversation_id,
        },
    )
    payload = {
        "v": EVENT_SCHEMA_VERSION,
        "event_type": "message.created",
        "tenant_id": str(tenant_id),
        "connection_id": str(connection_id),
        "conversation_id": str(conversation_id),
        "customer_id": str(customer_id),
        "visitor_id": visitor_id,
        "message_id": str(message_id),
        "sequence": sequence,
        "direction": "outbound",
        "sender_type": "bot",
        "draft_id": str(draft_id),
        "occurred_at": now.isoformat(),
        "trace_id": None,
    }
    await s.execute(
        text(
            "INSERT INTO outbox_events (tenant_id, aggregate_type, aggregate_id, event_type, "
            "payload) VALUES (:t, 'conversation', :c, 'message.created', CAST(:p AS jsonb))"
        ),
        {"t": tenant_id, "c": conversation_id, "p": json.dumps(payload)},
    )
    if provider != "webchat" and visitor_id:
        await enqueue_delivery(
            s,
            tenant_id=tenant_id,
            message_id=message_id,
            connection_id=connection_id,
            provider=provider,
            recipient_external_id=visitor_id,
            content=content,
        )
    return SendAiResult(sent=True, message_id=message_id, sequence=sequence)
