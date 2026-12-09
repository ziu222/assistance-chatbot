"""Unit tests for Phase 4: reply_policy, cross-lingual search, and draft validation."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.modules.agent_runtime.llm.openai import strict_schema
from app.modules.agent_runtime.order_step import OrderContext
from app.modules.agent_runtime.prompts import reply_policy_block
from app.modules.agent_runtime.schemas import DraftOut, Source
from app.modules.agent_runtime.tools import TOOL_SPECS, _SearchProducts
from app.modules.agent_runtime.validation import validate_draft
from app.modules.knowledge.infrastructure.catalog import search_catalog
from app.modules.orders.domain.order_flow import OrderFlowConfig
from app.modules.orders.infrastructure.repository import OrderRequest


def test_reply_policy_block_same_vs_cross_lingual() -> None:
    same = reply_policy_block(locale="vi", catalog_locale="vi", currency="VND")
    assert 'locale="vi"' in same
    assert 'catalog_locale="vi"' in same
    assert 'currency="VND"' in same
    assert 'convert_currency="false"' in same
    assert "catalog_query" not in same

    cross = reply_policy_block(locale="en", catalog_locale="vi", currency="VND")
    assert 'locale="en"' in cross
    assert 'catalog_locale="vi"' in cross
    assert "catalog_query" in cross


def test_validate_draft_multicurrency_and_multilingual_order_claim() -> None:
    src = [Source(type="product", id="p1")]
    valid = {("product", "p1")}

    usd_ok = DraftOut(
        reply="This jacket costs $25.50 in stock.", sources=src, needs_human=False, reason=""
    )
    assert (
        validate_draft(
            usd_ok, valid_sources=valid, known_amounts={2550}, currency="USD", locale="en"
        )
        == []
    )

    usd_bad = DraftOut(
        reply="This jacket costs $29.99 in stock.", sources=src, needs_human=False, reason=""
    )
    assert "amount_mismatch" in validate_draft(
        usd_bad, valid_sources=valid, known_amounts={2550}, currency="USD", locale="en"
    )

    jpy_ok = DraftOut(reply="価格は¥3,200です。", sources=src, needs_human=False, reason="")
    assert (
        validate_draft(
            jpy_ok, valid_sources=valid, known_amounts={3200}, currency="JPY", locale="ja"
        )
        == []
    )

    en_claim = DraftOut(
        reply="Your order has been confirmed for $25.50.",
        sources=src,
        needs_human=False,
        reason="",
    )
    assert "order_claim" in validate_draft(
        en_claim, valid_sources=valid, known_amounts={2550}, currency="USD", locale="en"
    )


def test_search_products_schema_supports_catalog_query_and_openai_strict() -> None:
    p_single = _SearchProducts.model_validate({"query": "áo khoác"})
    assert p_single.catalog_query is None

    p_cross = _SearchProducts.model_validate(
        {"query": "windbreaker", "catalog_query": "áo khoác gió", "limit": 4}
    )
    assert p_cross.catalog_query == "áo khoác gió"
    assert p_cross.limit == 4

    search_spec = TOOL_SPECS[0]["input_schema"]
    assert "catalog_query" in search_spec["properties"]
    assert search_spec["required"] == ["query"]

    strict = strict_schema(search_spec)
    assert set(strict["required"]) == {"query", "catalog_query", "limit"}
    assert strict["properties"]["catalog_query"] == {
        "anyOf": [search_spec["properties"]["catalog_query"], {"type": "null"}]
    }


def test_order_context_block_uses_locale_and_default_locale() -> None:
    cfg = OrderFlowConfig(
        confirm_text={
            "vi": "Em đã ghi nhận đơn ạ.",
            "en": "We have recorded your order request.",
        },
        payment_text={
            "vi": "Thanh toán COD.",
            "en": "Cash on delivery available.",
        },
    )
    req = OrderRequest(
        id=None,
        items=[{"sku": "SKU-1", "variant": "M", "quantity": 1}],
        customer={"name": "Bob", "phone": "+14155550199", "address": "10 Main St"},
        missing=[],
    )
    ctx = OrderContext(release_id=uuid4(), config=cfg, provider="webchat", request=req)
    en_block = ctx.block(locale="en", default_locale="vi")
    assert "We have recorded your order request." in en_block
    assert "Cash on delivery available." in en_block
    assert "recipient name" in en_block


@pytest.mark.asyncio
async def test_search_catalog_uses_union_sql_when_catalog_query_differs() -> None:
    executed: list[tuple[str, dict]] = []

    class _FakeSession:
        async def execute(self, stmt, params):
            executed.append((str(stmt), dict(params)))
            return []

    tid = uuid4()
    await search_catalog(_FakeSession(), tid, "windbreaker", 3, catalog_query="áo khoác gió")
    assert len(executed) == 1
    sql_cross, params_cross = executed[0]
    assert (
        "GREATEST(word_similarity(:q, search_text), word_similarity(:cq, search_text))" in sql_cross
    )
    assert params_cross["q"] == "windbreaker"
    assert params_cross["cq"] == "ao khoac gio"

    executed.clear()
    await search_catalog(_FakeSession(), tid, "áo khoác gió", 3, catalog_query="ao khoac gio")
    assert len(executed) == 1
    sql_same, params_same = executed[0]
    assert "GREATEST" not in sql_same
    assert "cq" not in params_same
