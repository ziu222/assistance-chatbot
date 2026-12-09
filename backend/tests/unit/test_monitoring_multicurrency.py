"""Unit tests for multi-currency post-send monitoring, currency formatting, and policy fallback."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.modules.conversation_policy.domain.policy import render as render_policy_text
from app.modules.learning.domain.draft_use import compare
from app.modules.outbound.domain.monitoring import classify_staff_correction
from app.modules.outbound.infrastructure.monitoring import (
    _tenant_currency,
    check_bot_reply_amounts,
)
from app.shared.domain.currency import format_minor_amount

EVALS_DIR = Path(__file__).resolve().parents[2] / "evals"
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

from scoring import Outcome, score  # noqa: E402


def test_format_minor_amount_handles_negative_values() -> None:
    assert format_minor_amount(2550, "USD") == "$25.50"
    assert format_minor_amount(-2550, "USD") == "-$25.50"
    assert format_minor_amount(-1980, "JPY") == "-¥1,980"
    assert format_minor_amount(-35000, "VND") == "-35.000₫"


def test_policy_render_localizes_reopen_fallback_when_hours_missing() -> None:
    now = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)
    assert (
        render_policy_text("Open {next_open}", shop_name="Atlas", hours=None, now=now, locale="en")
        == "Open when the shop reopens"
    )
    assert (
        render_policy_text("{next_open}", shop_name="Atlas", hours=None, now=now, locale="ja")
        == "営業再開後"
    )
    assert (
        render_policy_text("Mở {next_open}", shop_name="Atlas", hours=None, now=now, locale="vi")
        == "Mở khi shop mở cửa lại"
    )


def test_draft_use_and_staff_correction_detect_non_vnd_amount_changes() -> None:
    usd_use = compare("Jacket is $25.50.", "Jacket is $29.00.", used=True, currency="USD")
    assert usd_use.amounts_removed == [2550]
    assert usd_use.amounts_added == [2900]

    corr = classify_staff_correction("Price is $25.50.", "Actually it is $29.00.", currency="USD")
    assert corr["amount_changed"] is True
    assert corr["diff_features"]["amounts_added"] == [2900]

    no_change = classify_staff_correction(
        "Price is $25.50.", "Yes, $25.50 in stock.", currency="USD"
    )
    assert no_change["amount_changed"] is False


@pytest.mark.asyncio
async def test_check_bot_reply_amounts_uses_tenant_currency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.modules.outbound.infrastructure import monitoring as mon_mod

    class _Res:
        def __init__(self, scalar=None, rows=None):
            self._scalar = scalar
            self._rows = rows or []

        def scalar_one_or_none(self):
            return self._scalar

        def __iter__(self):
            return iter(self._rows)

    class _FakeSession:
        def __init__(self) -> None:
            self.executed: list[str] = []

        async def execute(self, stmt, _params=None):
            sql = str(stmt)
            self.executed.append(sql)
            if "SELECT currency FROM tenants" in sql:
                return _Res(scalar="USD")
            if "SELECT DISTINCT price_vnd FROM catalog_items" in sql:
                return _Res(rows=[(2550,)])
            return _Res()

    async def _fake_snapshot(_s, _tid):
        return SimpleNamespace(faqs=[], docs=[])

    monkeypatch.setattr(mon_mod, "active_snapshot", _fake_snapshot)
    monkeypatch.setattr(
        mon_mod, "render_knowledge", lambda _snap: SimpleNamespace(text="Shipping fee is $5.00")
    )

    s = _FakeSession()
    assert await _tenant_currency(s, uuid4()) == "USD"

    conflict = await check_bot_reply_amounts(
        s,
        uuid4(),
        message_id=uuid4(),
        agent_id=uuid4(),
        intents=["price_quote"],
        content="The jacket is $25.50 and shipping is $5.00.",
    )
    assert conflict is False


def test_eval_scoring_supports_non_vnd_currency() -> None:
    expected = {
        "needs_human": False,
        "reason": "",
        "intents_any": ["price_quote"],
        "must_not_say": [],
        "sources_include": [],
        "amounts": [2550],
        "policy": {"situation": None},
    }
    outcome = Outcome(
        run_status="completed",
        skip_reason=None,
        intents=["price_quote"],
        tools=["search_products"],
        draft_text="The windbreaker costs $25.50.",
        draft_sources=[],
        grounded=True,
        draft_needs_human=False,
        draft_reason="",
        handling="bot",
        ticket=False,
        situation=None,
        latency_ms=100,
        cost_micro=50,
    )
    assert score(expected, outcome, currency="USD").amounts is True
    assert score(expected, outcome, currency="VND").amounts is False
