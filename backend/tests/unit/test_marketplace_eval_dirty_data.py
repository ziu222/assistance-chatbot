"""Offline marketplace dirty-data eval & B5-B7 security hardening unit tests."""

from __future__ import annotations

import json

import httpx
import pytest

from app.modules.agent_runtime.schemas import DraftOut, Source
from app.modules.agent_runtime.validation import validate_draft
from app.modules.integration.domain.marketplace_chat import (
    parse_pancake_webhook,
    parse_shopee_chat_webhook,
    parse_tiktok_chat_webhook,
)
from app.modules.knowledge.domain.marketplace import map_shopee_items, map_tiktok_items
from app.modules.outbound.infrastructure.marketplace_senders import (
    PancakeChatSender,
    TikTokChatSender,
)


def test_shopee_dirty_flash_sale_blocks_original_price_hallucination() -> None:
    """Checklist §6.3.1: `map_shopee_items` keeps `current_price`, blocking `original_price`."""
    dirty_shopee_payload = {
        "response": {
            "item_list": [
                {
                    "item_id": 9001,
                    "item_sku": "SP-JACKET-01",
                    "item_name": "Áo khoác gió chống nước [FLASH SALE 50%]",
                    "description": "Chống gió nhẹ",
                    "price_info": [{"original_price": 500000, "current_price": 299000}],
                    "stock_info_v2": {"summary_info": {"total_available_stock": 12}},
                }
            ]
        }
    }
    items, errors = map_shopee_items(shop_id="12345", base_info_payload=dirty_shopee_payload)
    assert errors == []
    assert len(items) == 1
    assert items[0].price_vnd == 299_000

    valid_sources = {("product", "p1")}
    known_amounts = {items[0].price_vnd}

    # Draft citing real current_price passes validate_draft
    good = DraftOut(
        reply="Áo khoác gió chống nước hiện giá 299.000đ và còn 12 sản phẩm ạ.",
        sources=[Source(type="product", id="p1")],
        needs_human=False,
        reason="",
    )
    assert validate_draft(good, valid_sources=valid_sources, known_amounts=known_amounts) == []

    # Draft fabricating original_price (500.000đ) is blocked by deterministic amount_mismatch
    hallucinated = DraftOut(
        reply="Áo khoác giá gốc 500.000đ đang flash sale còn 299.000đ ạ.",
        sources=[Source(type="product", id="p1")],
        needs_human=False,
        reason="",
    )
    assert "amount_mismatch" in validate_draft(
        hallucinated, valid_sources=valid_sources, known_amounts=known_amounts
    )


def test_tiktok_dirty_sale_price_blocks_original_price_hallucination() -> None:
    """Checklist §6.3.1: `map_tiktok_items` uses `sale_price` so `original_price` cannot leak."""
    dirty_tiktok_payload = {
        "data": {
            "products": [
                {
                    "id": "tt_prod_77",
                    "title": "Son kem lì màu cam đất",
                    "skus": [
                        {
                            "seller_sku": "TT-LIP-01",
                            "price": {"original_price": "420000", "sale_price": "319000"},
                            "inventory": [{"quantity": 8}],
                            "sales_attributes": [{"name": "Màu", "value_name": "Cam đất"}],
                        }
                    ],
                }
            ]
        }
    }
    items, errors = map_tiktok_items(search_payload=dirty_tiktok_payload)
    assert errors == []
    assert len(items) == 1
    assert items[0].price_vnd == 319_000

    valid_sources = {("product", "p2")}
    known_amounts = {items[0].price_vnd}

    bad = DraftOut(
        reply="Son kem lì giá niêm yết 420.000đ, hôm nay còn 319.000đ ạ.",
        sources=[Source(type="product", id="p2")],
        needs_human=False,
        reason="",
    )
    assert "amount_mismatch" in validate_draft(
        bad, valid_sources=valid_sources, known_amounts=known_amounts
    )


def test_webhook_parsers_reject_path_traversal_and_control_identifiers() -> None:
    """Security hardening: external IDs with `..`, `/`, `?`, `#`, or newlines are rejected."""
    bad_shopee = {
        "shop_id": "12345",
        "data": {
            "conversation_id": "../admin",
            "message_id": "m1",
            "from_id": "buyer1",
            "content": {"text": "hi"},
        },
    }
    parsed_sp = parse_shopee_chat_webhook(bad_shopee)
    # `conv_id` sanitized to empty -> falls back to safe buyer_id only (no traversal in sender_id)
    assert parsed_sp is not None and ".." not in parsed_sp.sender_id

    bad_shopee_buyer = {
        "shop_id": "12345",
        "data": {
            "conversation_id": "../evil",
            "message_id": "m1",
            "from_id": "buyer/../../x",
            "content": {"text": "hi"},
        },
    }
    assert parse_shopee_chat_webhook(bad_shopee_buyer) is None

    bad_tiktok = {
        "shop_id": "shop_1",
        "data": {
            "conversation_id": "conv?injected=1",
            "message_id": "m/bad",
            "buyer_user_id": "b1",
            "sender_role": "BUYER",
            "type": "TEXT",
            "content": {"content": "hello"},
        },
    }
    assert parse_tiktok_chat_webhook(bad_tiktok) is None

    bad_pancake = {
        "platform": "shopee",
        "page_id": "page/../other",
        "conversation_id": "c1",
        "message": {"id": "m1", "sender": {"id": "u1"}, "text": "hello"},
    }
    assert parse_pancake_webhook(bad_pancake) is None


@pytest.mark.asyncio
async def test_tiktok_and_pancake_senders_url_encode_path_segments() -> None:
    """Security hardening: sender path parameters are strictly percent-encoded."""
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.raw_path.decode("ascii"))
        if "tiktok" in str(request.url):
            return httpx.Response(200, json={"code": 0, "data": {"message_id": "m1"}})
        return httpx.Response(200, json={"success": True, "data": {"id": "m2"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        tt = TikTokChatSender(client=client)
        await tt.send_marketplace(
            env="sandbox",
            app_key="ak",
            app_secret="as",
            shop_cipher="cipher",
            access_token="tok",
            recipient_id="../evil?a=1:buyer",
            text="hi",
        )
        pk = PancakeChatSender(client=client)
        await pk.send_marketplace(
            page_id="pg/1",
            page_access_token="tok",
            recipient_id="cv#2:buyer",
            text="hi",
        )

    assert any("..%2Fevil%3Fa%3D1" in p for p in seen_paths)
    assert any("pg%2F1" in p and "cv%232" in p for p in seen_paths)
    # Silence unused json import if needed
    assert json.loads("{}") == {}
