"""Kiểm thử hàm thuần `send_decision`: mặc định chặn, mọi lý do chặn, lượt nhiều ý định."""

from dataclasses import replace

import pytest

from app.modules.outbound.domain.gate import AiGateInput, send_decision

_CFG = {"template_key": "faq_sales_quote", "template_version": 5, "prompt_version": "v1"}


def _passing(**overrides) -> AiGateInput:
    base = AiGateInput(
        ai_enabled=True,
        auto_send=True,
        intents=("faq",),
        enabled_intents=frozenset({"faq", "greeting"}),
        handoff_intents=frozenset({"complaint", "human_request"}),
        run_config_key=_CFG,
        enabled_config_keys={"faq": _CFG, "greeting": _CFG},
        served_model_ok=True,
        grounded=True,
        validation_problems=(),
        needs_human=False,
        order_active=False,
        product_mismatch=False,
        handling="bot",
        conversation_status="open",
        based_on_sequence=5,
        latest_customer_sequence=5,
        human_replied_after=False,
        bot_streak=0,
        max_bot_streak=3,
        provider="webchat",
        channel_allowed=True,
        catalog_stale=False,
    )
    return replace(base, **overrides)


def test_default_input_is_blocked_fail_closed():
    assert send_decision(AiGateInput()) == "kill_switch"


def test_passing_input_allows_send():
    assert send_decision(_passing()) is None
    assert send_decision(_passing(intents=("greeting", "faq"))) is None
    # Cả Messenger và Zalo OA đều đã có adapter gửi.
    assert send_decision(_passing(provider="messenger", channel_allowed=True)) is None
    assert send_decision(_passing(provider="zalo_oa", channel_allowed=True)) is None
    assert send_decision(_passing(provider="zalo_oa", channel_allowed=False)) == "channel"


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"ai_enabled": False}, "kill_switch"),
        ({"auto_send": False}, "kill_switch"),
        ({"intents": ()}, "intent_not_enabled"),
        ({"intents": ("product_info",)}, "intent_not_enabled"),
        ({"intents": ("faq", "discount_request")}, "intent_not_enabled"),
        ({"intents": ("faq", "order_intent")}, "intent_not_enabled"),
        ({"intents": ("faq", "other")}, "intent_not_enabled"),
        (
            {
                "intents": ("faq",),
                "enabled_intents": frozenset({"faq"}),
                "handoff_intents": frozenset({"faq"}),
            },
            "intent_not_enabled",
        ),
        ({"run_config_key": None}, "config_changed"),
        ({"run_config_key": _CFG | {"prompt_version": "v2"}}, "config_changed"),
        ({"enabled_config_keys": {}}, "config_changed"),
        ({"served_model_ok": False}, "model_not_primary"),
        ({"grounded": False}, "not_grounded"),
        ({"validation_problems": ("amount_mismatch",)}, "not_grounded"),
        ({"needs_human": True}, "needs_human"),
        ({"order_active": True}, "order_flow"),
        ({"product_mismatch": True}, "product_mismatch"),
        ({"handling": "human"}, "handling"),
        ({"handling": "waiting_human"}, "handling"),
        ({"conversation_status": "closed"}, "handling"),
        ({"based_on_sequence": 0}, "stale"),
        ({"latest_customer_sequence": 6}, "stale"),
        ({"human_replied_after": True}, "stale"),
        ({"bot_streak": 3}, "bot_streak"),
        ({"bot_streak": 4}, "bot_streak"),
        ({"provider": "shopee"}, "channel_capped_to_learning"),
        ({"provider": "tiktok"}, "channel_capped_to_learning"),
        ({"provider": "pancake_shopee"}, "channel_capped_to_learning"),
        ({"provider": "telegram"}, "channel"),
        ({"channel_allowed": False}, "channel"),
        ({"catalog_stale": True}, "catalog_stale"),
        ({"locale_pack_available": False, "locale": "fr"}, "locale_pack_missing"),
        (
            {"locale": "en", "autopilot_locales": frozenset({"vi"}), "locale_pack_available": True},
            "locale_not_enabled",
        ),
        ({"locale": "", "autopilot_locales": frozenset({"vi"})}, "locale_not_enabled"),
    ],
)
def test_every_block_reason(overrides, expected):
    assert send_decision(_passing(**overrides)) == expected


def test_multilingual_autopilot_allows_enabled_locale_with_pack():
    assert (
        send_decision(
            _passing(
                locale="en",
                autopilot_locales=frozenset({"vi", "en"}),
                locale_pack_available=True,
            )
        )
        is None
    )


@pytest.mark.asyncio
async def test_load_locale_gate_context_checks_is_exact():
    from types import SimpleNamespace
    from uuid import uuid4

    from app.modules.outbound.stage import _load_locale_gate_context

    class _Res:
        def __init__(self, row):
            self._row = row

        def first(self):
            return self._row

    class _FakeSession:
        def __init__(self, row):
            self._row = row

        async def execute(self, *_args, **_kwargs):
            return _Res(self._row)

    en_row = SimpleNamespace(
        locale="en-US", default_locale="vi", autopilot_locales=["vi", "en"], currency="USD"
    )
    loc, auto_locs, pack_ok, cur = await _load_locale_gate_context(
        _FakeSession(en_row), uuid4(), uuid4()
    )
    assert (loc, auto_locs, pack_ok, cur) == ("en", frozenset({"vi", "en"}), True, "USD")

    fr_row = SimpleNamespace(
        locale="fr", default_locale="vi", autopilot_locales=["vi"], currency="VND"
    )
    loc2, auto_locs2, pack_ok2, cur2 = await _load_locale_gate_context(
        _FakeSession(fr_row), uuid4(), uuid4()
    )
    assert (loc2, auto_locs2, pack_ok2, cur2) == ("fr", frozenset({"vi"}), False, "VND")


def test_block_priority_order_cheap_checks_first():
    # kill_switch thắng mọi lý do phía sau
    assert (
        send_decision(
            _passing(ai_enabled=False, grounded=False, needs_human=True, catalog_stale=True)
        )
        == "kill_switch"
    )
    # intent_not_enabled thắng config_changed và not_grounded
    assert (
        send_decision(_passing(intents=("other",), run_config_key=None, grounded=False))
        == "intent_not_enabled"
    )
    # config_changed thắng model_not_primary
    assert (
        send_decision(
            _passing(run_config_key=_CFG | {"prompt_version": "v2"}, served_model_ok=False)
        )
        == "config_changed"
    )
