"""Unit tests cho Phase B5 — Knowledge MDM, Shopee/TikTok Sandbox Adapter & Policy Presets."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.modules.conversation_policy.domain.hours import SCHEDULE_PRESETS, BusinessHours
from app.modules.knowledge.domain.marketplace import (
    map_shopee_items,
    map_tiktok_items,
    redact_url_secrets,
    sign_shopee_public,
    sign_shopee_shop,
    sign_tiktok_v2,
)
from app.modules.knowledge.domain.mdm import (
    MdmDomainError,
    assert_manual_editable,
    evaluate_source_health,
)

NOW = datetime(2026, 12, 14, 15, 30, tzinfo=UTC)


class TestSourceOwnershipAndHealth:
    def test_blocks_manual_edit_on_managed_sources(self) -> None:
        assert_manual_editable("csv")
        assert_manual_editable("manual")
        for managed in ("sheets", "shopee", "tiktok"):
            with pytest.raises(MdmDomainError) as exc:
                assert_manual_editable(managed)
            assert exc.value.code == "source_managed_item"
            assert exc.value.details == [managed]

    def test_evaluates_source_health_states(self) -> None:
        assert (
            evaluate_source_health(
                source="shopee",
                configured=False,
                has_credentials=False,
                last_run_status=None,
                last_synced_at=None,
                last_error=None,
                refresh_expires_at=None,
                now=NOW,
            ).status
            == "not_configured"
        )
        assert (
            evaluate_source_health(
                source="shopee",
                configured=True,
                has_credentials=False,
                last_run_status=None,
                last_synced_at=None,
                last_error=None,
                refresh_expires_at=None,
                now=NOW,
            ).status
            == "misconfigured"
        )
        assert (
            evaluate_source_health(
                source="shopee",
                configured=True,
                has_credentials=True,
                last_run_status="ok",
                last_synced_at=NOW - timedelta(hours=1),
                last_error=None,
                refresh_expires_at=NOW - timedelta(minutes=1),
                now=NOW,
            ).status
            == "auth_expired"
        )
        assert (
            evaluate_source_health(
                source="tiktok",
                configured=True,
                has_credentials=True,
                last_run_status="failed",
                last_synced_at=NOW - timedelta(hours=2),
                last_error="rate_limited",
                refresh_expires_at=NOW + timedelta(days=30),
                now=NOW,
            ).status
            == "rate_limited"
        )
        assert (
            evaluate_source_health(
                source="sheets",
                configured=True,
                has_credentials=False,
                last_run_status="ok",
                last_synced_at=NOW - timedelta(hours=30),
                last_error=None,
                refresh_expires_at=None,
                now=NOW,
            ).status
            == "stale"
        )
        assert (
            evaluate_source_health(
                source="shopee",
                configured=True,
                has_credentials=True,
                last_run_status="ok",
                last_synced_at=NOW - timedelta(hours=2),
                last_error=None,
                refresh_expires_at=NOW + timedelta(days=20),
                now=NOW,
            ).status
            == "healthy"
        )


class TestMarketplaceSigningAndMappers:
    def test_shopee_and_tiktok_signing_and_url_redaction(self) -> None:
        pub_sig = sign_shopee_public("1001", "/api/v2/auth/access_token/get", 1700000000, "secret")
        shop_sig = sign_shopee_shop(
            "1001", "/api/v2/product/get_item_list", 1700000000, "tok_abc", "9001", "secret"
        )
        tt_sig = sign_tiktok_v2(
            "/product/202309/products/search",
            {"app_key": "ak1", "timestamp": 1700000000, "shop_cipher": "CIPHER", "sign": "old"},
            '{"status":"ACTIVATE"}',
            "tt_secret",
        )
        assert len(pub_sig) == 64 and len(shop_sig) == 64 and len(tt_sig) == 64
        assert pub_sig != shop_sig

        redacted = redact_url_secrets(
            "https://openplatform.sandbox.test-stable.shopee.sg/api/v2/product/get_item_list"
            "?partner_id=1001&access_token=secret123&sign=deadbeef&offset=0"
        )
        assert "secret123" not in redacted
        assert "deadbeef" not in redacted
        assert "access_token=REDACTED" in redacted
        assert "offset=0" in redacted

    def test_maps_shopee_sandbox_fixture_using_current_price_only(self) -> None:
        base_payload = {
            "error": "",
            "response": {
                "item_list": [
                    {
                        "item_id": 88001122,
                        "item_name": "[Mã GIẢM 30K] Áo Khoác Gió Chống Nước 🔥 #aokhoac",
                        "item_sku": "AK-SP-01",
                        "description": "Chất vải dù 2 lớp #thoitrang",
                        "has_model": True,
                        "price_info": [{"original_price": 500000, "current_price": 320000}],
                    }
                ]
            },
        }
        models = {
            "88001122": [
                {
                    "model_id": 1,
                    "model_name": "Đen,M",
                    "price_info": [{"original_price": 500000, "current_price": 320000}],
                    "stock_info_v2": {"summary_info": {"total_available_stock": 14}},
                },
                {
                    "model_id": 2,
                    "model_name": "Trắng,L",
                    "price_info": [{"original_price": 500000, "current_price": 320000}],
                    "stock_info_v2": {"summary_info": {"total_available_stock": 0}},
                },
            ]
        }
        items, errs = map_shopee_items(
            shop_id="554433", base_info_payload=base_payload, models_by_item_id=models
        )
        assert errs == []
        assert len(items) == 1
        item = items[0]
        assert item.external_id == "88001122"
        assert item.sku == "AK-SP-01"
        assert item.price_vnd == 320000
        assert item.url == "https://shopee.vn/product/554433/88001122"
        assert item.variants == [
            {"size": "M", "color": "Đen", "stock": 14},
            {"size": "L", "color": "Trắng", "stock": 0},
        ]
        assert "ma giam" not in item.search_text
        assert "ao khoac gio chong nuoc" in item.search_text

    def test_maps_tiktok_sandbox_fixture_using_sale_price_and_attributes(self) -> None:
        search_payload = {
            "code": 0,
            "data": {
                "products": [
                    {
                        "id": "17293847561",
                        "title": "Son Kem Lì Glow Lab [Flash Sale] #sonkem",
                        "description": "Lì mịn cả ngày",
                        "skus": [
                            {
                                "seller_sku": "GL-SON-01",
                                "price": {
                                    "currency": "VND",
                                    "tax_exclusive_price": "350000",
                                    "sale_price": "249000",
                                },
                                "sales_attributes": [
                                    {"name": "Màu", "value_name": "Đỏ đất"},
                                    {"name": "Dung tích", "value_name": "5ml"},
                                ],
                                "inventory": [{"warehouse_id": "w1", "quantity": 8}],
                            }
                        ],
                    }
                ]
            },
        }
        items, errs = map_tiktok_items(search_payload=search_payload)
        assert errs == []
        assert len(items) == 1
        item = items[0]
        assert item.external_id == "17293847561"
        assert item.sku == "GL-SON-01"
        assert item.price_vnd == 249000
        assert item.variants == [{"size": "5ml", "color": "Đỏ đất", "stock": 8}]
        assert item.url == "https://shop.tiktok.com/view/product/17293847561"


def test_policy_schedule_presets_validate_as_business_hours() -> None:
    assert len(SCHEDULE_PRESETS) >= 4
    for preset in SCHEDULE_PRESETS:
        hours = BusinessHours(weekly=preset["weekly"])  # type: ignore[arg-type]
        assert hours.weekly
