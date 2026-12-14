"""Read model của inbox: SQL thẳng, mọi truy vấn lọc tenant_id từ session nhân viên."""

import base64
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.inbox.domain.diagnostics import (
    ConversationDiagnostics,
    ConversationDiagnosticsInput,
    LatestRunSummary,
    evaluate_conversation_diagnostics,
)
from app.modules.outbound.domain.channels import (
    capabilities_for,
    has_disallowed_external_link,
    is_duplicate_reply_in_window,
)
from app.shared.domain.tenant import TenantContext

_SELECT = (
    "SELECT c.id, c.status, c.last_sequence, c.last_message_at, c.last_message_preview, "
    "c.unread_count, c.version, c.handling, c.locale, c.locale_source, c.created_at, c.closed_at, "
    "cu.id AS customer_id, cu.display_name AS customer_name, "
    "ch.id AS connection_id, ch.provider, "
    "(SELECT max(m.occurred_at) FROM messages m "
    "WHERE m.tenant_id = c.tenant_id AND m.conversation_id = c.id "
    "AND m.sender_type = 'customer') AS last_customer_at "
    "FROM conversations c "
    "JOIN customers cu ON (cu.tenant_id, cu.id) = (c.tenant_id, c.customer_id) "
    "JOIN channel_connections ch ON (ch.tenant_id, ch.id) = (c.tenant_id, c.channel_connection_id) "
    "WHERE c.tenant_id = :t "
)


class InvalidCursor(ValueError):
    pass


def encode_cursor(at: datetime, conversation_id: UUID) -> str:
    return base64.urlsafe_b64encode(f"{at.isoformat()}|{conversation_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        at, cid = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(at), UUID(cid)
    except (ValueError, UnicodeError) as exc:
        raise InvalidCursor from exc


def _capabilities_json(provider: str) -> dict | None:
    caps = capabilities_for(provider)
    if caps is None:
        return None
    return {
        "reply_window_seconds": (
            int(caps.reply_window.total_seconds()) if caps.reply_window is not None else None
        ),
        "supports_links": caps.supports_links,
        "supports_buttons": caps.supports_buttons,
        "max_text_length": caps.max_text_length,
    }


def _reply_window_expires_at(provider: str, last_customer_at: datetime | None) -> str | None:
    caps = capabilities_for(provider)
    if caps is None or caps.reply_window is None or last_customer_at is None:
        return None
    return (last_customer_at + caps.reply_window).isoformat()


def conversation_json(r) -> dict:
    return {
        "id": str(r.id),
        "status": r.status,
        "last_sequence": r.last_sequence,
        "last_message_at": r.last_message_at.isoformat() if r.last_message_at else None,
        "last_message_preview": r.last_message_preview,
        "unread_count": r.unread_count,
        "version": r.version,
        "handling": r.handling,
        "locale": getattr(r, "locale", None),
        "locale_source": getattr(r, "locale_source", "default"),
        "created_at": r.created_at.isoformat(),
        "closed_at": r.closed_at.isoformat() if r.closed_at else None,
        "customer": {"id": str(r.customer_id), "display_name": r.customer_name},
        "connection": {"id": str(r.connection_id), "provider": r.provider},
        "capabilities": _capabilities_json(r.provider),
        "reply_window_expires_at": _reply_window_expires_at(r.provider, r.last_customer_at),
    }


async def list_conversations(
    s: AsyncSession,
    ctx: TenantContext,
    *,
    status: str | None,
    cursor: str | None,
    limit: int,
    provider: str | None = None,
    queue: str | None = None,
) -> tuple[list, str | None]:
    sql = _SELECT + "AND c.last_message_at IS NOT NULL "  # chỉ hội thoại đã có tin
    params: dict = {"t": ctx.tenant_id, "limit": limit + 1}
    if status:
        sql += "AND c.status = :status "
        params["status"] = status
    if provider:
        sql += "AND ch.provider = :provider "
        params["provider"] = provider
    if queue == "needs_attention":
        sql += (
            "AND c.status = 'open' AND (c.handling = 'waiting_human' "
            "OR EXISTS (SELECT 1 FROM handoff_requests h "
            "WHERE h.tenant_id = c.tenant_id AND h.conversation_id = c.id "
            "AND h.status IN ('open', 'claimed'))) "
        )
    elif queue == "pending_orders":
        sql += (
            "AND EXISTS (SELECT 1 FROM order_requests o "
            "WHERE o.tenant_id = c.tenant_id AND o.conversation_id = c.id "
            "AND o.status IN ('collecting', 'ready')) "
        )
    elif queue == "ai_handling":
        sql += "AND c.status = 'open' AND c.handling = 'bot' "
    if cursor:
        params["at"], params["cid"] = decode_cursor(cursor)
        sql += "AND (c.last_message_at, c.id) < (:at, :cid) "
    # Khớp index ix_conversation_list (tenant_id, status, last_message_at DESC, id DESC).
    sql += "ORDER BY c.last_message_at DESC, c.id DESC LIMIT :limit"
    rows = (await s.execute(text(sql), params)).all()
    page = rows[:limit]
    next_cursor = (
        encode_cursor(page[-1].last_message_at, page[-1].id) if len(rows) > limit else None
    )
    return page, next_cursor


async def workbench_summary(s: AsyncSession, ctx: TenantContext) -> dict[str, int]:
    """Đếm số lượng hội thoại theo từng hàng đợi nghiệp vụ trên bàn làm việc CSKH."""
    row = (
        await s.execute(
            text(
                """
                SELECT
                  count(*) FILTER (
                    WHERE c.status = 'open' AND c.last_message_at IS NOT NULL
                  ) AS all_open,
                  count(*) FILTER (
                    WHERE c.status = 'open' AND c.last_message_at IS NOT NULL
                      AND (
                        c.handling = 'waiting_human'
                        OR EXISTS (
                          SELECT 1 FROM handoff_requests h
                          WHERE h.tenant_id = c.tenant_id
                            AND h.conversation_id = c.id
                            AND h.status IN ('open', 'claimed')
                        )
                      )
                  ) AS needs_attention,
                  count(*) FILTER (
                    WHERE c.last_message_at IS NOT NULL
                      AND EXISTS (
                        SELECT 1 FROM order_requests o
                        WHERE o.tenant_id = c.tenant_id
                          AND o.conversation_id = c.id
                          AND o.status IN ('collecting', 'ready')
                      )
                  ) AS pending_orders,
                  count(*) FILTER (
                    WHERE c.status = 'open'
                      AND c.last_message_at IS NOT NULL
                      AND c.handling = 'bot'
                  ) AS ai_handling,
                  count(*) FILTER (
                    WHERE c.status = 'closed' AND c.last_message_at IS NOT NULL
                  ) AS closed
                FROM conversations c
                WHERE c.tenant_id = :t
                """
            ),
            {"t": ctx.tenant_id},
        )
    ).one()
    return {
        "all_open": int(row.all_open),
        "needs_attention": int(row.needs_attention),
        "pending_orders": int(row.pending_orders),
        "ai_handling": int(row.ai_handling),
        "closed": int(row.closed),
    }


async def get_conversation_diagnostics(
    s: AsyncSession,
    ctx: TenantContext,
    conversation_id: UUID,
) -> ConversationDiagnostics | None:
    """Nạp dữ liệu liên phân hệ và tính chẩn đoán trạng thái AI cho 1 hội thoại."""
    row = (
        await s.execute(
            text(
                """
                SELECT
                  c.status,
                  c.handling,
                  ch.provider,
                  ch.status AS connection_status,
                  ch.config AS connection_config,
                  (SELECT max(m.occurred_at) FROM messages m
                    WHERE m.tenant_id = c.tenant_id AND m.conversation_id = c.id
                      AND m.sender_type = 'customer') AS last_customer_at,
                  COALESCE(
                    (SELECT ai_enabled FROM tenant_ai_settings WHERE tenant_id = c.tenant_id),
                    false
                  ) AS ai_enabled,
                  COALESCE(
                    (SELECT daily_cost_cap_micro FROM tenant_ai_settings
                      WHERE tenant_id = c.tenant_id),
                    0
                  ) AS daily_cost_cap_micro,
                  COALESCE(
                    (SELECT allow_marketplace_autopilot FROM tenant_ai_settings
                      WHERE tenant_id = c.tenant_id),
                    false
                  ) AS allow_marketplace_autopilot,
                  COALESCE(
                    (SELECT sum(cost_micro) FROM usage_events
                      WHERE tenant_id = c.tenant_id
                        AND created_at >= date_trunc('day', now())),
                    0
                  ) AS spent_today_micro,
                  a.mode AS agent_mode,
                  COALESCE(
                    (SELECT count(*) FROM autopilot_intents ai
                      WHERE ai.tenant_id = c.tenant_id
                        AND ai.agent_id = a.id
                        AND ai.state = 'autopilot'),
                    0
                  ) AS autopilot_intents,
                  (SELECT h.reason FROM handoff_requests h
                    WHERE h.tenant_id = c.tenant_id
                      AND h.conversation_id = c.id
                      AND h.status IN ('open', 'claimed')
                    ORDER BY h.created_at DESC
                    LIMIT 1) AS open_handoff_reason,
                  (SELECT count(*) FROM order_requests o
                    WHERE o.tenant_id = c.tenant_id
                      AND o.conversation_id = c.id
                      AND o.status IN ('collecting', 'ready')) AS pending_order_count
                FROM conversations c
                JOIN channel_connections ch
                  ON (ch.tenant_id, ch.id) = (c.tenant_id, c.channel_connection_id)
                LEFT JOIN agents a
                  ON a.tenant_id = c.tenant_id AND a.channel_connection_id = c.channel_connection_id
                WHERE c.tenant_id = :t AND c.id = :id
                """
            ),
            {"t": ctx.tenant_id, "id": conversation_id},
        )
    ).first()
    if row is None:
        return None

    run_row = (
        await s.execute(
            text(
                """
                SELECT id, status, intents, started_at
                FROM agent_runs
                WHERE tenant_id = :t AND conversation_id = :id
                ORDER BY started_at DESC
                LIMIT 1
                """
            ),
            {"t": ctx.tenant_id, "id": conversation_id},
        )
    ).first()

    latest_run: LatestRunSummary | None = None
    if run_row is not None:
        intents = run_row.intents if isinstance(run_row.intents, list) else []
        primary_intent = str(intents[0]) if intents else None
        latest_run = LatestRunSummary(
            id=run_row.id,
            status=str(run_row.status),
            intent=primary_intent,
            started_at=run_row.started_at,
        )

    caps = capabilities_for(row.provider)
    now = datetime.now(UTC)
    expires_at = (
        row.last_customer_at + caps.reply_window
        if caps is not None and caps.reply_window is not None and row.last_customer_at is not None
        else None
    )

    cfg = row.connection_config if isinstance(row.connection_config, dict) else {}
    provider_auth_expired = (
        row.connection_status == "auth_expired" or cfg.get("health_status") == "auth_expired"
    )

    latest_draft_link_restricted = False
    latest_draft_duplicate_24h = False
    if caps is not None and (
        caps.allowed_link_domains is not None or caps.dedup_window is not None
    ):
        latest_draft_text = (
            await s.execute(
                text(
                    "SELECT d.text FROM agent_drafts d "
                    "JOIN agent_runs r ON r.tenant_id = d.tenant_id AND r.id = d.run_id "
                    "WHERE d.tenant_id = :t AND r.conversation_id = :id "
                    "ORDER BY d.created_at DESC LIMIT 1"
                ),
                {"t": ctx.tenant_id, "id": conversation_id},
            )
        ).scalar_one_or_none()
        if latest_draft_text:
            latest_draft_link_restricted = has_disallowed_external_link(
                latest_draft_text, caps.allowed_link_domains
            )
            if caps.dedup_window is not None:
                recent_rows = (
                    await s.execute(
                        text(
                            "SELECT m.content, m.occurred_at FROM messages m "
                            "WHERE m.tenant_id = :t AND m.conversation_id = :id "
                            "  AND m.direction = 'outbound' AND m.content IS NOT NULL "
                            "  AND m.occurred_at >= :since "
                            "ORDER BY m.occurred_at DESC LIMIT 50"
                        ),
                        {
                            "t": ctx.tenant_id,
                            "id": conversation_id,
                            "since": now - caps.dedup_window,
                        },
                    )
                ).all()
                latest_draft_duplicate_24h = is_duplicate_reply_in_window(
                    latest_draft_text,
                    [(r.content, r.occurred_at) for r in recent_rows],
                    now=now,
                    window=caps.dedup_window,
                )

    return evaluate_conversation_diagnostics(
        ConversationDiagnosticsInput(
            conversation_status=row.status,
            handling=row.handling,
            provider=row.provider,
            reply_window_expires_at=expires_at,
            now=now,
            ai_enabled=bool(row.ai_enabled),
            daily_cost_cap_micro=int(row.daily_cost_cap_micro),
            spent_today_micro=int(row.spent_today_micro),
            agent_mode=row.agent_mode,
            autopilot_intents=int(row.autopilot_intents),
            open_handoff_reason=row.open_handoff_reason,
            pending_order_count=int(row.pending_order_count),
            latest_run=latest_run,
            allow_marketplace_autopilot=bool(row.allow_marketplace_autopilot),
            marketplace_adapter_ready=bool(
                (caps.delivery_ready if caps is not None else False)
                or cfg.get("chat_adapter_enabled")
            ),
            provider_auth_expired=provider_auth_expired,
            latest_draft_link_restricted=latest_draft_link_restricted,
            latest_draft_duplicate_24h=latest_draft_duplicate_24h,
        )
    )


def diagnostics_json(d: ConversationDiagnostics) -> dict:
    return {
        "automation_active": d.automation_active,
        "status_code": d.status_code,
        "reason_code": d.reason_code,
        "bottleneck": d.bottleneck,
        "channel_max_mode": d.channel_max_mode,
        "daily_cost_cap_micro": d.daily_cost_cap_micro,
        "spent_today_micro": d.spent_today_micro,
        "reply_window_status": d.reply_window_status,
        "reply_window_expires_at": (
            d.reply_window_expires_at.isoformat() if d.reply_window_expires_at else None
        ),
        "open_handoff_reason": d.open_handoff_reason,
        "pending_order_count": d.pending_order_count,
        "latest_run": (
            {
                "id": str(d.latest_run.id),
                "status": d.latest_run.status,
                "intent": d.latest_run.intent,
                "started_at": (
                    d.latest_run.started_at.isoformat() if d.latest_run.started_at else None
                ),
            }
            if d.latest_run
            else None
        ),
    }


async def get_conversation(s: AsyncSession, ctx: TenantContext, conversation_id: UUID):
    return (
        await s.execute(
            text(_SELECT + "AND c.id = :id"), {"t": ctx.tenant_id, "id": conversation_id}
        )
    ).first()


async def list_linked_conversations(
    s: AsyncSession, ctx: TenantContext, customer_id: UUID, *, limit: int = 50
) -> list:
    """Liệt kê hội thoại của các khách liên kết trực tiếp 1 bậc (không bắc cầu)."""
    sql = (
        _SELECT + "AND c.customer_id IN ("
        "  SELECT CASE WHEN l.customer_a_id = :cid THEN l.customer_b_id ELSE l.customer_a_id END "
        "  FROM customer_links l "
        "  WHERE l.tenant_id = :t AND (l.customer_a_id = :cid OR l.customer_b_id = :cid)"
        ") "
        "ORDER BY c.last_message_at DESC NULLS LAST, c.id DESC LIMIT :limit"
    )
    return list(
        (await s.execute(text(sql), {"t": ctx.tenant_id, "cid": customer_id, "limit": limit})).all()
    )


async def list_messages(
    s: AsyncSession,
    ctx: TenantContext,
    conversation_id: UUID,
    after_sequence: int = 0,
    limit: int = 100,
) -> list:
    """Liệt kê tin nhắn sau `after_sequence`, kèm trạng thái giao tin kênh ngoài (nếu có)."""
    sql = (
        "SELECT m.id, m.sequence, m.direction, m.sender_type, m.sender_ref, "
        "m.content, m.status, m.occurred_at, m.external_message_id, "
        "d.status AS delivery_status "
        "FROM messages m "
        "LEFT JOIN outbound_deliveries d "
        "  ON d.tenant_id = m.tenant_id AND d.message_id = m.id "
        "WHERE m.tenant_id = :t AND m.conversation_id = :c AND m.sequence > :after "
        "ORDER BY m.sequence ASC LIMIT :limit"
    )
    return list(
        (
            await s.execute(
                text(sql),
                {
                    "t": ctx.tenant_id,
                    "c": conversation_id,
                    "after": after_sequence,
                    "limit": limit,
                },
            )
        ).all()
    )
