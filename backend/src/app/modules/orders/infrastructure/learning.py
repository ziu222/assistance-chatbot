"""Truy vấn tín hiệu `order_confirmed` theo tuần để gợi ý cập nhật `OrderFlow` (§4.3)."""

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.orders.domain.learning import (
    DEFAULT_WINDOW_DAYS,
    MIN_CONFIRMED_SAMPLES,
    ConfirmedOrderSignal,
    build_flow_suggestions,
)
from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.infrastructure.repository import current_flow


async def recent_confirmed_signals(
    s: AsyncSession, tenant_id: UUID, *, window_days: int = DEFAULT_WINDOW_DAYS
) -> list[ConfirmedOrderSignal]:
    rows = (
        await s.execute(
            text(
                "SELECT payload FROM learning_signals "
                "WHERE tenant_id = :t AND kind = 'order_confirmed' "
                "AND created_at >= now() - make_interval(days => :days) "
                "ORDER BY id DESC LIMIT 500"
            ),
            {"t": tenant_id, "days": window_days},
        )
    ).scalars()
    out: list[ConfirmedOrderSignal] = []
    for raw in rows:
        if not isinstance(raw, dict):
            continue
        out.append(
            ConfirmedOrderSignal(
                channel=str(raw.get("channel") or "webchat"),
                staff_edited=tuple(str(x) for x in (raw.get("staff_edited") or ())),
                missing_at_close=tuple(str(x) for x in (raw.get("missing_at_close") or ())),
                filled_fields=tuple(str(x) for x in (raw.get("filled_fields") or ())),
            )
        )
    return out


async def get_learning_suggestions(
    s: AsyncSession, tenant_id: UUID, *, window_days: int = DEFAULT_WINDOW_DAYS
) -> dict:
    current = await current_flow(s, tenant_id)
    cfg = current.config if current else OrderFlowConfig(enabled=False)
    signals = await recent_confirmed_signals(s, tenant_id, window_days=window_days)
    suggestions = build_flow_suggestions(signals, cfg)
    return {
        "window_days": window_days,
        "confirmed_count": len(signals),
        "min_samples": MIN_CONFIRMED_SAMPLES,
        "suggestions": [
            {
                "action": item.action,
                "field": item.field,
                "label": item.label,
                "count": item.count,
                "total": item.total,
                "ratio": item.ratio,
                "message": item.message,
            }
            for item in suggestions
        ],
    }
