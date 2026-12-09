"""REST API bản địa hóa: danh mục LocalePack/Currency và cấu hình tenant (thiết kế 07 §8.1)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.modules.identity.domain.authorization import StaffActor, authorize
from app.modules.identity.infrastructure import localization as loc_repo
from app.modules.identity.presentation.http.auth import Csrf, CurrentStaff
from app.shared.domain.localization import (
    available_locales_payload,
    missing_autopilot_locale_evals,
    validate_tenant_localization,
)
from app.shared.presentation.http_errors import ApiError

router = APIRouter(prefix="/api/v1")


class TenantLocalizationPatchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    default_locale: str | None = Field(default=None, min_length=2, max_length=32)
    supported_locales: list[str] | None = Field(default=None, min_length=1, max_length=20)
    autopilot_locales: list[str] | None = Field(default=None, max_length=20)
    currency: str | None = Field(default=None, min_length=3, max_length=3)


def _require(actor: StaffActor, action: str) -> None:
    if not authorize(actor, action, actor.tenant_id):
        raise ApiError(403, "forbidden", "Not allowed")


@router.get("/locales")
async def list_locales(_actor: CurrentStaff) -> dict:
    """Trả danh sách `LocalePack` và `CURRENCY_SPECS` hệ thống hỗ trợ."""
    return available_locales_payload()


@router.get("/tenant/localization")
async def get_tenant_localization(request: Request, actor: CurrentStaff) -> dict:
    _require(actor, "agent.read")
    async with request.app.state.session_factory() as s:
        cfg = await loc_repo.get_tenant_localization(s, actor.tenant_id)
    if cfg is None:
        raise ApiError(404, "not_found", "Tenant not found")
    return {
        "default_locale": cfg.default_locale,
        "supported_locales": list(cfg.supported_locales),
        "autopilot_locales": list(cfg.autopilot_locales),
        "currency": cfg.currency,
    }


@router.patch("/tenant/localization", dependencies=[Csrf])
async def update_tenant_localization(
    body: TenantLocalizationPatchIn, request: Request, actor: CurrentStaff
) -> dict:
    _require(actor, "agent.manage")
    if body.autopilot_locales is not None:
        _require(actor, "autopilot.manage")

    async with request.app.state.session_factory() as s, s.begin():
        cur = await loc_repo.lock_tenant_localization(s, actor.tenant_id)
        if cur is None:
            raise ApiError(404, "not_found", "Tenant not found")

        try:
            validated = validate_tenant_localization(
                default_locale=(
                    body.default_locale if body.default_locale is not None else cur.default_locale
                ),
                supported_locales=(
                    body.supported_locales
                    if body.supported_locales is not None
                    else cur.supported_locales
                ),
                autopilot_locales=(
                    body.autopilot_locales
                    if body.autopilot_locales is not None
                    else cur.autopilot_locales
                ),
                currency=body.currency if body.currency is not None else cur.currency,
            )
        except ValueError as exc:
            raise ApiError(422, "invalid_request", str(exc)) from exc

        newly_enabled = [
            loc
            for loc in validated.autopilot_locales
            if loc not in set(cur.autopilot_locales) and loc != validated.default_locale
        ]
        if newly_enabled:
            eval_counts = await loc_repo.active_eval_case_counts_by_locale(s, actor.tenant_id)
            missing_evals = missing_autopilot_locale_evals(
                cur.autopilot_locales,
                validated.autopilot_locales,
                default_locale=validated.default_locale,
                eval_counts_by_locale=eval_counts,
            )
            if missing_evals:
                joined = ", ".join(missing_evals)
                raise ApiError(
                    422,
                    "locale_eval_required",
                    f"Cannot enable autopilot for locale(s) without active eval coverage: {joined}",
                )

        await loc_repo.save_tenant_localization(s, actor.tenant_id, validated)

    return {
        "default_locale": validated.default_locale,
        "supported_locales": list(validated.supported_locales),
        "autopilot_locales": list(validated.autopilot_locales),
        "currency": validated.currency,
    }
