"""Unit tests cho Phase B1 — Nền tảng BLL chung (Budget, RBAC, ActorContext, HTTP mapping)."""

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.shared.application.bll import (
    ActorContext,
    BusinessRuleViolation,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.shared.domain.budget import MicroUsdBudget
from app.shared.domain.rbac import Capability, Role, capabilities_for_role, has_capability
from app.shared.presentation import http_errors


class TestMicroUsdBudget:
    def test_from_usd_and_status_transitions(self) -> None:
        b = MicroUsdBudget.from_usd("5.00", spent_micro=1_250_000)
        assert b.cap_micro == 5_000_000
        assert b.remaining_micro == 3_750_000
        assert b.utilization_pct == 25.0
        assert b.status == "healthy"
        assert b.format_cap_usd() == "$5.00"
        assert b.format_spent_usd() == "$1.25"

        warn = MicroUsdBudget.from_usd(Decimal("10"), spent_micro=8_000_000)
        assert warn.status == "warning"
        assert not warn.is_exhausted

        exhausted = MicroUsdBudget.from_usd("2.50", spent_micro=2_500_000)
        assert exhausted.status == "exhausted"
        assert exhausted.is_exhausted
        assert exhausted.remaining_micro == 0

    def test_unlimited_zero_cap(self) -> None:
        b = MicroUsdBudget(cap_micro=0, spent_micro=999_000)
        assert b.is_unlimited
        assert b.status == "unlimited"
        assert b.utilization_pct == 0.0
        assert not b.is_exhausted

    def test_rejects_negative_or_invalid_amounts(self) -> None:
        with pytest.raises(ValueError):
            MicroUsdBudget(cap_micro=-1)
        with pytest.raises(ValueError):
            MicroUsdBudget.from_usd("-2.5")
        with pytest.raises(ValueError):
            MicroUsdBudget.from_usd("not-a-number")


class TestRbacMatrix:
    def test_role_hierarchy_capabilities(self) -> None:
        assert has_capability("staff", Capability.CONVERSATION_REPLY)
        assert has_capability("staff", Capability.ORDER_FULFILL)
        assert not has_capability("staff", Capability.CHANNEL_MANAGE)
        assert not has_capability("staff", Capability.CUSTOMER_ERASE_PII)

        # DB `tenant_memberships.role` lưu 'agent' cho nhân viên không phải admin/owner.
        assert has_capability("agent", Capability.CONVERSATION_REPLY)
        assert has_capability("agent", Capability.ORDER_FULFILL)
        assert not has_capability("agent", Capability.CHANNEL_MANAGE)
        assert not has_capability("agent", Capability.CUSTOMER_ERASE_PII)

        assert has_capability("admin", Capability.CHANNEL_MANAGE)
        assert has_capability("admin", Capability.CUSTOMER_ERASE_PII)
        assert has_capability("admin", Capability.AUTOPILOT_EMERGENCY_PAUSE)
        assert not has_capability("admin", Capability.AUTOPILOT_PROMOTE)

        assert has_capability("owner", Capability.AUTOPILOT_PROMOTE)
        assert capabilities_for_role(Role.STAFF) < capabilities_for_role(Role.ADMIN)
        assert capabilities_for_role(Role.ADMIN) < capabilities_for_role(Role.OWNER)

    def test_unknown_role_returns_false(self) -> None:
        assert not has_capability("guest", Capability.CONVERSATION_READ)


class TestActorContextAndHttpErrors:
    def test_actor_require_enforces_capability(self) -> None:
        staff = ActorContext.from_raw(tenant_id=uuid4(), user_id=uuid4(), role="staff")
        staff.require(Capability.CONVERSATION_REPLY)
        agent = ActorContext.from_raw(tenant_id=uuid4(), user_id=uuid4(), role="agent")
        assert agent.role == Role.STAFF
        agent.require(Capability.CONVERSATION_REPLY)
        with pytest.raises(PermissionDeniedError) as exc_info:
            staff.require(Capability.CHANNEL_MANAGE)
        assert exc_info.value.status == 403
        assert exc_info.value.code == "forbidden"

    def test_business_rule_violation_maps_to_standard_http_error(self) -> None:
        app = FastAPI()
        http_errors.install(app)

        @app.get("/conflict")
        async def _conflict():
            raise ResourceConflictError("version_conflict", "Stale version")

        @app.get("/missing")
        async def _missing():
            raise ResourceNotFoundError("order_not_found", "Order missing")

        @app.get("/rule")
        async def _rule():
            raise BusinessRuleViolation(
                "missing_required_fields",
                "Thiếu SĐT nhận hàng",
                details=["customer.phone"],
            )

        client = TestClient(app)
        r1 = client.get("/conflict")
        assert r1.status_code == 409
        assert r1.json()["error"]["code"] == "version_conflict"

        r2 = client.get("/missing")
        assert r2.status_code == 404
        assert r2.json()["error"]["code"] == "order_not_found"

        r3 = client.get("/rule")
        assert r3.status_code == 422
        assert r3.json()["error"]["code"] == "missing_required_fields"
        assert r3.json()["error"]["details"] == ["customer.phone"]
