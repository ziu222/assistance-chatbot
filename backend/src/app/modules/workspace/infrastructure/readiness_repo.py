"""Read-model repository tổng hợp độ sẵn sàng vận hành cho một tenant (SQL thuần lọc tenant_id)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.workspace.domain.readiness import WorkspaceSnapshot


async def load_workspace_snapshot(s: AsyncSession, tenant_id: UUID) -> WorkspaceSnapshot:
    """Tổng hợp toàn bộ chỉ số sẵn sàng & vận hành trong ngày của tenant."""
    row = (
        await s.execute(
            text(
                """
                SELECT
                  (SELECT count(*) FROM channel_connections
                    WHERE tenant_id = :t AND status = 'active') AS active_channels,
                  (SELECT count(*) FROM faq_entries
                    WHERE tenant_id = :t AND status <> 'archived')
                  + (SELECT count(*) FROM knowledge_docs
                    WHERE tenant_id = :t AND status <> 'archived')
                  + (SELECT count(*) FROM catalog_items
                    WHERE tenant_id = :t AND active = true) AS knowledge_items,
                  EXISTS(SELECT 1 FROM tenant_policy WHERE tenant_id = :t) AS has_policy,
                  COALESCE(
                    (SELECT auto_send FROM tenant_policy WHERE tenant_id = :t),
                    false
                  ) AS policy_auto_send,
                  (SELECT count(*) FROM agents WHERE tenant_id = :t) AS total_agents,
                  (SELECT count(*) FROM agents
                    WHERE tenant_id = :t AND mode = 'shadow') AS shadow_agents,
                  (SELECT count(*) FROM agents
                    WHERE tenant_id = :t AND mode = 'learning') AS learning_agents,
                  (SELECT count(*) FROM autopilot_intents
                    WHERE tenant_id = :t AND state = 'autopilot') AS autopilot_intents,
                  COALESCE(
                    (SELECT ai_enabled FROM tenant_ai_settings WHERE tenant_id = :t),
                    false
                  ) AS ai_enabled,
                  COALESCE(
                    (SELECT daily_cost_cap_micro FROM tenant_ai_settings WHERE tenant_id = :t),
                    0
                  ) AS daily_cost_cap_micro,
                  COALESCE(
                    (SELECT sum(cost_micro) FROM usage_events
                      WHERE tenant_id = :t AND created_at >= date_trunc('day', now())),
                    0
                  ) AS spent_today_micro,
                  (SELECT count(*) FROM conversations
                    WHERE tenant_id = :t AND status = 'open') AS open_conversations,
                  (SELECT count(*) FROM handoff_requests
                    WHERE tenant_id = :t AND status = 'open') AS waiting_handoffs,
                  (SELECT count(*) FROM order_requests
                    WHERE tenant_id = :t AND status IN ('collecting', 'ready')) AS pending_orders
                """
            ),
            {"t": tenant_id},
        )
    ).one()

    return WorkspaceSnapshot(
        active_channels=int(row.active_channels),
        knowledge_items=int(row.knowledge_items),
        has_policy_release=bool(row.has_policy),
        policy_auto_send=bool(row.policy_auto_send),
        total_agents=int(row.total_agents),
        shadow_agents=int(row.shadow_agents),
        learning_agents=int(row.learning_agents),
        autopilot_intents=int(row.autopilot_intents),
        ai_enabled=bool(row.ai_enabled),
        daily_cost_cap_micro=int(row.daily_cost_cap_micro),
        spent_today_micro=int(row.spent_today_micro),
        open_conversations=int(row.open_conversations),
        waiting_handoffs=int(row.waiting_handoffs),
        pending_orders=int(row.pending_orders),
    )


async def find_first_unassigned_channel(s: AsyncSession, tenant_id: UUID) -> UUID | None:
    """Tìm kênh active đầu tiên chưa gắn Agent (ưu tiên webchat)."""
    row = (
        await s.execute(
            text(
                """
                SELECT c.id
                FROM channel_connections c
                LEFT JOIN agents a
                  ON a.tenant_id = c.tenant_id AND a.channel_connection_id = c.id
                WHERE c.tenant_id = :t AND c.status = 'active' AND a.id IS NULL
                ORDER BY (c.provider = 'webchat') DESC, c.created_at ASC
                LIMIT 1
                """
            ),
            {"t": tenant_id},
        )
    ).first()
    return row[0] if row else None
