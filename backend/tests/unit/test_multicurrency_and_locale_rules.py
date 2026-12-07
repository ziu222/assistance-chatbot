"""Unit tests cho tiền tệ ISO-4217, rule đa ngôn ngữ, chặn tự chốt đơn và SĐT E.164 (ADR-0040)."""

import pytest

from app.modules.agent_runtime.rules import apply_rules
from app.modules.agent_runtime.schemas import DraftOut, Source
from app.modules.agent_runtime.validation import validate_draft
from app.modules.conversation_policy.domain.policy import PolicyConfig, detect_handoff
from app.modules.orders.domain.order_flow import claims_order_placed, extract_phone
from app.shared.domain.currency import format_minor_amount, normalize_currency
from app.shared.domain.text import extract_amounts


@pytest.mark.parametrize(
    ("currency", "text", "expected_minor"),
    [
        ("USD", "Total is $25.50 plus $5 shipping", {2_550, 500}),
        ("USD", "Price: $1,250.99 or 99.00 USD", {125_099, 9_900}),
        ("USD", "Size 38, ships in 3 days, 2 items", set()),
        ("EUR", "€19,99 or 1.250,50 EUR", {1_999, 125_050}),
        ("SGD", "S$30.50", {3_050}),
        ("THB", "ราคา ฿450.50 หรือ 1,200 บาท", {45_050, 120_000}),
        ("JPY", "価格は¥1,980（送料500円）です", {1_980, 500}),
        ("JPY", "3日間で2個お届けします", set()),
    ],
)
def test_extract_amounts_across_iso4217_currencies(
    currency: str, text: str, expected_minor: set[int]
):
    assert extract_amounts(text, currency=currency) == expected_minor


def test_format_minor_amount_and_currency_validation():
    assert format_minor_amount(149_000, "VND") == "149.000₫"
    assert format_minor_amount(2_550, "USD") == "$25.50"
    assert format_minor_amount(125_000, "USD") == "$1,250.00"
    assert format_minor_amount(1_980, "JPY") == "¥1,980"
    assert normalize_currency(" usd ") == "USD"
    with pytest.raises(ValueError):
        normalize_currency("BTC")


@pytest.mark.parametrize(
    ("texts", "expected_locale", "expected_substr"),
    [
        (["Xin chào shop"], "vi", "Dạ em chào"),
        (["Hello!"], "en", "How can I help"),
        (["Thank you!"], "en", "You're welcome"),
        (["こんにちは！"], "ja", "こんにちは"),
        (["ありがとうございます。"], "ja", "どういたしまして"),
    ],
)
def test_apply_rules_greets_and_thanks_in_customer_language(
    texts: list[str], expected_locale: str, expected_substr: str
):
    out = apply_rules(texts)
    assert out is not None
    assert out.kind == "canned"
    assert out.locale == expected_locale
    assert expected_substr in out.reply


@pytest.mark.parametrize(
    "texts",
    [
        ["cho em gặp nhân viên"],
        ["I want to talk to a person please"],
        ["Can I get a refund?"],
        ["人間のスタッフに代わってください"],
    ],
)
def test_handoff_phrases_work_across_all_registered_locales(texts: list[str]):
    rule_out = apply_rules(texts)
    assert rule_out is not None and rule_out.kind == "handoff"

    pol_out = detect_handoff(PolicyConfig(), texts)
    assert pol_out is not None and pol_out[0] == "phrase"


def test_word_boundary_prevents_false_positive_handoff_in_latin():
    # 'scam' không được khớp nhầm vào từ chứa 'scam' như 'scampi'
    assert apply_rules(["Do you sell frozen scampi?"]) is None


@pytest.mark.parametrize(
    "reply",
    [
        "Dạ đơn hàng của anh/chị đã được xác nhận ạ.",
        "Your order has been confirmed and will ship soon!",
        "We successfully placed your order.",
        "ご注文が確定しました。ありがとうございます。",
    ],
)
def test_validate_draft_blocks_order_claims_in_vi_en_and_ja(reply: str):
    assert claims_order_placed(reply) is True
    d = DraftOut(reply=reply, sources=[Source(type="faq", id="f1")], needs_human=False, reason="")
    problems = validate_draft(d, valid_sources={("faq", "f1")}, known_amounts=set())
    assert "order_claim" in problems


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["SĐT mình là 0912 345 678 nhé"], "0912345678"),
        (["Call me at +84 909-888-777"], "0909888777"),
        (["My US number is +1 (415) 555-2671"], "+14155552671"),
        (["日本の番号は +81 90-1234-5678 です"], "+819012345678"),
        (["Cho mình 2 cái áo size 38"], None),
    ],
)
def test_extract_phone_supports_vietnamese_and_e164_international(
    texts: list[str], expected: str | None
):
    assert extract_phone(texts) == expected


def test_extract_phone_can_disable_non_vn_international():
    assert extract_phone(["+1 415 555 2671"], allow_international=False) is None
    assert extract_phone(["+84 912 345 678"], allow_international=False) == "0912345678"
