"""Unit & contract tests cho `LocalePack` registry và bộ nhận diện ngôn ngữ đa hệ chữ (ADR-0040)."""

import pytest

from app.shared.domain.locale_detect import detect_conversation_locale
from app.shared.domain.locale_pack import (
    ORDER_FIELD_KEYS,
    bounded_metric_locale,
    load_locale_packs,
    matches_order_claim,
    normalize_locale_tag,
    resolve_locale_pack,
)


def test_all_registered_locale_packs_satisfy_safety_and_field_contracts():
    packs = load_locale_packs()
    assert {"vi", "en", "ja"} <= set(packs.keys())

    for code, pack in packs.items():
        assert pack.code == code
        assert set(pack.order_fields.keys()) == set(ORDER_FIELD_KEYS)

        for pos in pack.safety.positive_order_claim_examples:
            assert matches_order_claim(pos, pack), f"[{code}] failed to catch order claim: {pos!r}"
        for neg in pack.safety.negative_order_claim_examples:
            assert not matches_order_claim(neg, pack), (
                f"[{code}] false positive order claim: {neg!r}"
            )


def test_bcp47_normalization_and_safe_fallback_resolution():
    assert normalize_locale_tag("  EN_US ") == "en-us"
    assert normalize_locale_tag("vi-VN") == "vi-vn"
    assert normalize_locale_tag("invalid/tag!!") == ""

    en_res = resolve_locale_pack("en-US")
    assert en_res.is_exact is True
    assert en_res.resolved == "en"
    assert en_res.pack.code == "en"

    ja_res = resolve_locale_pack("ja-JP")
    assert ja_res.is_exact is True
    assert ja_res.resolved == "ja"

    # Ngôn ngữ chưa cài đặt -> hạ cấp an toàn về fallback, đánh dấu is_exact=False để khóa Autopilot
    unknown = resolve_locale_pack("fr-FR", fallback="en")
    assert unknown.is_exact is False
    assert unknown.resolved == "en"
    assert unknown.pack.code == "en"

    # Prometheus metric label luôn bị chặn cardinality
    assert bounded_metric_locale("en-GB") == "en"
    assert bounded_metric_locale("ja") == "ja"
    assert bounded_metric_locale("fr-CA") == "other"
    assert bounded_metric_locale(None) == "other"


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["Áo khoác gió size M còn hàng không shop?"], "vi"),
        (["ao thun basic sz L gia bn shop oi, con hang khong"], "vi"),
        (["cho minh hoi phi ship noi thanh bao nhieu"], "vi"),
        (["Hello! How much is shipping for this jacket, and is it in stock?"], "en"),
        (["Could you please check the price and return policy?"], "en"),
        (["こんにちは、このジャケットの在庫と価格を教えてください。"], "ja"),
        (["注文の送料はいくらですか？"], "ja"),
        (["안녕하세요 이 제품 재고 있나요?"], "ko"),
        (["สวัสดีครับ สินค้านี้มีของไหมครับ"], "th"),
    ],
)
def test_multi_script_and_diacriticless_detection(texts: list[str], expected: str):
    decision = detect_conversation_locale(
        texts,
        supported_locales=("vi", "en", "ja"),
        default_locale="vi",
    )
    assert decision.locale == expected
    assert decision.source == "detected"


def test_kanji_only_disambiguates_using_supported_locales():
    # Câu chỉ gồm chữ Hán ('在庫確認'): shop hỗ trợ 'ja' mà không có 'zh' -> chọn 'ja'
    ja_shop = detect_conversation_locale(["在庫確認"], supported_locales=("vi", "ja"))
    assert ja_shop.locale == "ja"

    zh_default = detect_conversation_locale(["在庫確認"], supported_locales=("vi", "en"))
    assert zh_default.locale == "zh"


def test_hysteresis_prevents_flicker_on_short_neutral_turns():
    # Lượt 1: khách mở đầu bằng tiếng Anh -> xác lập 'en'
    d1 = detect_conversation_locale(
        ["Hello, how much is this cotton t-shirt?"],
        supported_locales=("vi", "en", "ja"),
        default_locale="vi",
    )
    assert d1.locale == "en" and d1.changed is True

    # Các lượt ngắn tiếp theo: mã SKU, size, SĐT, 'OK' -> phải giữ nguyên 'en', không lật về 'vi'
    for short_turn in ["OK", "XL", "OT-001", "+84 909 123 456", "2", "yes"]:
        d_next = detect_conversation_locale(
            [short_turn],
            current_locale=d1.locale,
            current_source=d1.source,
            supported_locales=("vi", "en", "ja"),
            default_locale="vi",
        )
        assert d_next.locale == "en", f"flickered on {short_turn!r}"
        assert d_next.changed is False

    # Khi khách thật sự chuyển hẳn sang tiếng Nhật hoặc tiếng Việt rõ ràng -> mới cập nhật
    d_switch_ja = detect_conversation_locale(
        ["すみません、日本語でお願いできますか？"],
        current_locale=d1.locale,
        current_source=d1.source,
        supported_locales=("vi", "en", "ja"),
    )
    assert d_switch_ja.locale == "ja" and d_switch_ja.changed is True


def test_staff_override_and_widget_hint_precedence():
    # Nhân viên đã ghim tay 'en' -> giữ nguyên kể cả khi khách gõ tiếng Việt
    pinned = detect_conversation_locale(
        ["Dạ shop ơi cho em hỏi giá áo này ạ"],
        current_locale="en",
        current_source="staff_override",
        supported_locales=("vi", "en"),
    )
    assert pinned.locale == "en"
    assert pinned.source == "staff_override"
    assert pinned.changed is False

    # Hội thoại mới có widget_hint='en' và khách chỉ gửi mã SKU -> dùng widget_hint
    hinted = detect_conversation_locale(
        ["OT-001"],
        widget_hint="en-US",
        supported_locales=("vi", "en"),
        default_locale="vi",
    )
    assert hinted.locale == "en"
    assert hinted.source == "widget_hint"

    # Nếu widget_hint='fr' nằm ngoài supported_locales của shop -> rơi về default_locale ('vi')
    unsupported_hint = detect_conversation_locale(
        ["OT-001"],
        widget_hint="fr-FR",
        supported_locales=("vi", "en"),
        default_locale="vi",
    )
    assert unsupported_hint.locale == "vi"
    assert unsupported_hint.source == "default"
