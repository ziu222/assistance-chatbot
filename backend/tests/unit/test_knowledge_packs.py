import re

import pytest
from pydantic import ValidationError

from app.modules.knowledge.domain.packs import (
    StarterPack,
    find_unfilled_placeholders,
    get_pack,
    load_packs,
    render_pack,
)
from app.modules.knowledge.domain.topics import TOPICS

_PLACEHOLDER_STRIP_RE = re.compile(r"\{\{[^}]+\}\}")


def test_all_starter_packs_load_cover_all_topics_and_leak_no_hardcoded_numbers():
    packs = load_packs()
    assert list(packs) == ["general_retail", "fashion", "cosmetics", "electronics_home"]

    for pack in packs.values():
        covered = {t for faq in pack.faqs for t in faq.topics}
        assert covered == set(TOPICS), f"pack {pack.id} missing topics: {set(TOPICS) - covered}"
        for faq in pack.faqs:
            for field_name, text in (("question", faq.question), ("answer", faq.answer)):
                without_placeholders = _PLACEHOLDER_STRIP_RE.sub("", text)
                assert not re.search(r"\d", without_placeholders), (
                    f"pack {pack.id} faq {faq.key}.{field_name} leaks hardcoded number: {text!r}"
                )


def test_find_unfilled_placeholders_deduplicates_in_order():
    found = find_unfilled_placeholders(
        "Phí {{phi_ship_noi_thanh}} và {{ phi_ship_tinh }}",
        "Nhắc lại {{phi_ship_noi_thanh}} hoặc {{dieu_kien_freeship}}",
    )
    assert found == ["phi_ship_noi_thanh", "phi_ship_tinh", "dieu_kien_freeship"]
    assert find_unfilled_placeholders("Không có biến nào") == []


def test_render_pack_substitutes_filled_values_and_filters_selected_keys():
    pack = get_pack("general_retail")
    rendered = render_pack(
        pack,
        values={
            "gio_mo_cua": " 9h - 21h ",
            "phi_ship_noi_thanh": "25.000đ",
            "phi_ship_tinh": "   ",
        },
        selected_keys=["hours", "shipping_fee"],
    )
    assert [r.key for r in rendered] == ["hours", "shipping_fee"]
    assert rendered[0].unfilled_placeholders == ()
    assert "9h - 21h" in rendered[0].answer
    assert "25.000đ" in rendered[1].answer
    assert rendered[1].unfilled_placeholders == ("phi_ship_tinh", "dieu_kien_freeship")

    with pytest.raises(ValueError, match="unknown faq keys"):
        render_pack(pack, values={}, selected_keys=["does_not_exist"])


def test_starter_pack_schema_rejects_undeclared_placeholders_and_unknown_topics():
    with pytest.raises(ValidationError, match="undeclared placeholders"):
        StarterPack.model_validate(
            {
                "id": "bad_pack",
                "name": "Bad",
                "description": "Bad",
                "placeholders": [],
                "faqs": [
                    {
                        "key": "q1",
                        "question": "Giờ mở cửa?",
                        "answer": "Mở {{gio_mo_cua}}",
                        "topics": ["hours"],
                    }
                ],
            }
        )

    with pytest.raises(ValidationError, match="unknown topics"):
        StarterPack.model_validate(
            {
                "id": "bad_topic",
                "name": "Bad",
                "description": "Bad",
                "placeholders": [],
                "faqs": [
                    {
                        "key": "q1",
                        "question": "Hỏi gì?",
                        "answer": "Trả lời",
                        "topics": ["not_a_topic"],
                    }
                ],
            }
        )
