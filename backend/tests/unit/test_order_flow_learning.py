"""Unit tests cho tổng hợp gợi ý quy trình đặt hàng từ tín hiệu `order_confirmed`."""

import pytest

from app.modules.orders.domain.learning import (
    ConfirmedOrderSignal,
    apply_flow_suggestion,
    build_flow_suggestions,
)
from app.modules.orders.domain.order_flow import OrderFlowConfig


def _sig(
    *,
    edited: tuple[str, ...] = (),
    filled: tuple[str, ...] = (),
    missing: tuple[str, ...] = (),
) -> ConfirmedOrderSignal:
    return ConfirmedOrderSignal(
        channel="webchat",
        staff_edited=edited,
        filled_fields=filled,
        missing_at_close=missing,
    )


def test_returns_empty_below_min_samples():
    cfg = OrderFlowConfig()
    signals = [_sig(edited=("delivery_time",), filled=("delivery_time",))] * 4
    assert build_flow_suggestions(signals, cfg) == []


def test_suggests_adding_frequently_staff_filled_optional_field():
    cfg = OrderFlowConfig()  # delivery_time not required by default
    signals = [_sig(edited=("delivery_time",), filled=("name", "phone", "delivery_time"))] * 8 + [
        _sig(edited=(), filled=("name", "phone"))
    ] * 2
    suggestions = build_flow_suggestions(signals, cfg)
    assert len(suggestions) == 1
    s = suggestions[0]
    assert s.action == "add_field"
    assert s.field == "delivery_time"
    assert s.count == 8 and s.total == 10 and s.ratio == 0.8


def test_ignores_staff_edited_when_field_was_cleared_not_filled():
    cfg = OrderFlowConfig()
    # Staff touched delivery_time to clear it (not in filled_fields)
    signals = [_sig(edited=("delivery_time",), filled=("name", "phone"))] * 6
    assert build_flow_suggestions(signals, cfg) == []


def test_suggests_removing_frequently_missing_non_protected_required_field():
    cfg = OrderFlowConfig()  # address is required and non-protected
    signals = [_sig(missing=("address",))] * 7 + [_sig(missing=())] * 3
    suggestions = build_flow_suggestions(signals, cfg)
    assert len(suggestions) == 1
    s = suggestions[0]
    assert s.action == "remove_field"
    assert s.field == "address"
    assert s.count == 7 and s.total == 10


def test_never_suggests_removing_protected_phone_field():
    cfg = OrderFlowConfig()
    signals = [_sig(missing=("phone",))] * 10
    assert build_flow_suggestions(signals, cfg) == []


def test_apply_flow_suggestion_add_and_remove_and_guards():
    cfg = OrderFlowConfig()
    added = apply_flow_suggestion(cfg, "add_field", "delivery_time")
    assert "delivery_time" in added.required_fields
    assert "delivery_time" not in cfg.required_fields  # immutable

    removed = apply_flow_suggestion(added, "remove_field", "address")
    assert "address" not in removed.required_fields

    with pytest.raises(ValueError):
        apply_flow_suggestion(cfg, "add_field", "name")  # already required
    with pytest.raises(ValueError):
        apply_flow_suggestion(cfg, "remove_field", "phone")  # protected
    with pytest.raises(ValueError):
        apply_flow_suggestion(cfg, "remove_field", "note")  # not required
