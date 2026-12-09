"""Truy cập DB cho cấu hình bản địa hóa cấp tenant và `users.ui_locale` (thiết kế 07 §8.1)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.domain.currency import DEFAULT_CURRENCY
from app.shared.domain.locale_pack import DEFAULT_LOCALE
from app.shared.domain.localization import TenantLocalization


async def get_tenant_localization(s: AsyncSession, tenant_id: UUID) -> TenantLocalization | None:
    row = (
        await s.execute(
            text(
                "SELECT default_locale, supported_locales, autopilot_locales, currency "
                "FROM tenants WHERE id = :t"
            ),
            {"t": tenant_id},
        )
    ).first()
    if row is None:
        return None
    return TenantLocalization(
        default_locale=row.default_locale or DEFAULT_LOCALE,
        supported_locales=tuple(row.supported_locales or (DEFAULT_LOCALE,)),
        autopilot_locales=tuple(row.autopilot_locales or (DEFAULT_LOCALE,)),
        currency=row.currency or DEFAULT_CURRENCY,
    )


async def lock_tenant_localization(s: AsyncSession, tenant_id: UUID) -> TenantLocalization | None:
    row = (
        await s.execute(
            text(
                "SELECT default_locale, supported_locales, autopilot_locales, currency "
                "FROM tenants WHERE id = :t FOR UPDATE"
            ),
            {"t": tenant_id},
        )
    ).first()
    if row is None:
        return None
    return TenantLocalization(
        default_locale=row.default_locale or DEFAULT_LOCALE,
        supported_locales=tuple(row.supported_locales or (DEFAULT_LOCALE,)),
        autopilot_locales=tuple(row.autopilot_locales or (DEFAULT_LOCALE,)),
        currency=row.currency or DEFAULT_CURRENCY,
    )


async def save_tenant_localization(
    s: AsyncSession, tenant_id: UUID, cfg: TenantLocalization
) -> None:
    await s.execute(
        text(
            "UPDATE tenants SET default_locale = :def_loc, "
            "supported_locales = :sup_loc, autopilot_locales = :auto_loc, "
            "currency = :cur WHERE id = :t"
        ),
        {
            "def_loc": cfg.default_locale,
            "sup_loc": list(cfg.supported_locales),
            "auto_loc": list(cfg.autopilot_locales),
            "cur": cfg.currency,
            "t": tenant_id,
        },
    )


async def active_eval_case_counts_by_locale(s: AsyncSession, tenant_id: UUID) -> dict[str, int]:
    """Đếm số ca eval đang hoạt động (`eval_cases.active = true`) theo từng `locale` của tenant."""
    rows = await s.execute(
        text(
            "SELECT locale, count(*) AS n FROM eval_cases "
            "WHERE tenant_id = :t AND active GROUP BY locale"
        ),
        {"t": tenant_id},
    )
    return {str(r.locale): int(r.n) for r in rows}


async def update_user_ui_locale(s: AsyncSession, user_id: UUID, ui_locale: str) -> None:
    await s.execute(
        text("UPDATE users SET ui_locale = :loc WHERE id = :u"),
        {"loc": ui_locale, "u": user_id},
    )
