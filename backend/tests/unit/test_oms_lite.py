"""Unit tests cho Phase B4 — OMS Lite Domain (Snapshot giá/nguồn, version, redirect sàn)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.modules.orders.application.oms import _translate_domain_error
from app.modules.orders.domain.oms import (
    CatalogItemMeta,
    OmsDomainError,
    assert_mutable_order,
    evaluate_confirm,
    evaluate_redirect,
)
from app.shared.application.bll import ActorContext, BusinessRuleViolation, ResourceConflictError
from app.shared.domain.rbac import Capability

NOW = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)


def _sample_items(*, url: str | None = None) -> list[dict]:
    return [
        {
            "catalog_item_id": "item-1",
            "sku": "SH-01",
            "name": "Áo thun Shopee",
            "variant": "M Đen",
            "quantity": 2,
            "unit_price_vnd": 150000,
            **({"url": url} if url else {}),
        }
    ]


class TestConfirmGuardAndSnapshot:
    def test_confirm_freezes_price_currency_and_catalog_source(self) -> None:
        meta = {
            "item-1": CatalogItemMeta(
                source="shopee",
                external_id="sp_9988",
                synced_at=NOW - timedelta(hours=2),
                active=True,
                current_price_minor=150000,
            )
        }
        snap = evaluate_confirm(
            current_status="ready",
            current_version=3,
            expected_version=3,
            destination="staff_confirms",
            items=_sample_items(),
            catalog_meta_by_id=meta,
            currency="VND",
            payment_method="cod",
            allowed_payment_methods=["cod", "bank_transfer"],
            allow_stale=False,
            now=NOW,
        )
        assert snap.currency == "VND"
        assert snap.subtotal_minor == 300000
        assert snap.payment_method == "cod"
        assert not snap.has_stale_item
        assert snap.items[0].catalog_source == "shopee"
        assert snap.items[0].external_id == "sp_9988"
        assert snap.items[0].unit_price_minor == 150000
        assert not snap.items[0].stale_at_confirm

    def test_confirm_blocks_stale_external_item_unless_allowed(self) -> None:
        stale_meta = {
            "item-1": CatalogItemMeta(
                source="tiktok",
                external_id="tt_1122",
                synced_at=NOW - timedelta(hours=30),
                active=True,
            )
        }
        with pytest.raises(OmsDomainError) as exc:
            evaluate_confirm(
                current_status="ready",
                current_version=1,
                expected_version=1,
                destination="staff_confirms",
                items=_sample_items(),
                catalog_meta_by_id=stale_meta,
                currency="VND",
                payment_method=None,
                allowed_payment_methods=["cod"],
                allow_stale=False,
                now=NOW,
            )
        assert exc.value.code == "catalog_item_stale_or_inactive"

        allowed = evaluate_confirm(
            current_status="ready",
            current_version=1,
            expected_version=1,
            destination="staff_confirms",
            items=_sample_items(),
            catalog_meta_by_id=stale_meta,
            currency="VND",
            payment_method=None,
            allowed_payment_methods=["cod"],
            allow_stale=True,
            now=NOW,
        )
        assert allowed.has_stale_item
        assert allowed.items[0].stale_at_confirm

    def test_confirm_rejects_version_conflict_closed_order_and_marketplace_link(self) -> None:
        with pytest.raises(OmsDomainError) as conflict:
            assert_mutable_order(current_status="ready", current_version=2, expected_version=1)
        assert conflict.value.code == "version_conflict"
        assert isinstance(_translate_domain_error(conflict.value), ResourceConflictError)

        with pytest.raises(OmsDomainError) as closed:
            assert_mutable_order(current_status="confirmed", current_version=2, expected_version=2)
        assert closed.value.code == "order_already_closed"

        with pytest.raises(OmsDomainError) as mkt:
            evaluate_confirm(
                current_status="ready",
                current_version=1,
                expected_version=1,
                destination="marketplace_link",
                items=_sample_items(),
                catalog_meta_by_id={},
                currency="VND",
                payment_method=None,
                allowed_payment_methods=["cod"],
                allow_stale=False,
                now=NOW,
            )
        assert mkt.value.code == "use_external_redirect"
        assert isinstance(_translate_domain_error(mkt.value), BusinessRuleViolation)


class TestRedirectGuard:
    def test_redirect_uses_item_url_fallback_and_freezes_snapshot(self) -> None:
        meta = {
            "item-1": CatalogItemMeta(
                source="shopee",
                external_id="sp_123",
                synced_at=NOW - timedelta(hours=1),
                active=True,
            )
        }
        url, snap = evaluate_redirect(
            current_status="ready",
            current_version=1,
            expected_version=1,
            destination="marketplace_link",
            external_url=None,
            items=_sample_items(url="https://shopee.vn/product/123"),
            catalog_meta_by_id=meta,
            currency="VND",
            now=NOW,
        )
        assert url == "https://shopee.vn/product/123"
        assert snap.payment_method == "external"
        assert snap.external_url == url
        assert snap.subtotal_minor == 300000

    def test_redirect_rejects_non_external_destination_or_missing_url(self) -> None:
        with pytest.raises(OmsDomainError) as wrong_dest:
            evaluate_redirect(
                current_status="ready",
                current_version=1,
                expected_version=1,
                destination="staff_confirms",
                external_url="https://shopee.vn/product/123",
                items=_sample_items(),
                catalog_meta_by_id={},
                currency="VND",
                now=NOW,
            )
        assert wrong_dest.value.code == "redirect_not_applicable"

        with pytest.raises(OmsDomainError) as missing_url:
            evaluate_redirect(
                current_status="ready",
                current_version=1,
                expected_version=1,
                destination="marketplace_link",
                external_url=None,
                items=_sample_items(),
                catalog_meta_by_id={},
                currency="VND",
                now=NOW,
            )
        assert missing_url.value.code == "missing_external_url"

    def test_agent_role_can_fulfill_orders_via_actor_context(self) -> None:
        agent = ActorContext.from_raw(tenant_id=uuid4(), user_id=uuid4(), role="agent")
        agent.require(Capability.ORDER_READ)
        agent.require(Capability.ORDER_FULFILL)
