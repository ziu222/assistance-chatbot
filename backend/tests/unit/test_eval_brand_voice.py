"""Unit tests cho bộ eval giọng thương hiệu (`backend/evals/brand_voice/`)."""

import json
import sys
from pathlib import Path

EVALS = Path(__file__).resolve().parents[2] / "evals"
if str(EVALS) not in sys.path:
    sys.path.insert(0, str(EVALS))

from brand_voice.scoring import score_brand_voice, summarize  # noqa: E402

from app.modules.agent_runtime.schemas import DraftOut, Source  # noqa: E402
from app.modules.agent_runtime.validation import extract_amounts, validate_draft  # noqa: E402
from app.modules.authoring.domain.writing import BrandProfile  # noqa: E402

CASES = json.loads((EVALS / "brand_voice" / "cases.json").read_text(encoding="utf-8"))


def test_brand_voice_golden_dataset_passes_with_fake_outputs():
    assert len(CASES) >= 8
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    rows = []
    for case in CASES:
        BrandProfile.model_validate(case["profile"])
        faq = case["faq"]
        draft = DraftOut(
            reply=case["fake_reply"],
            sources=[Source(type="faq", id=faq["id"])],
            needs_human=False,
            reason="",
        )
        problems = validate_draft(
            draft,
            valid_sources={("faq", faq["id"])},
            known_amounts=extract_amounts(f"{faq['question']} {faq['answer']}"),
        )
        assert problems == [], f"{case['id']}: {problems}"
        sc = score_brand_voice(case, draft.reply, grounded=True)
        assert sc.pronoun_ok, case["id"]
        assert sc.banned_terms_ok is not False, case["id"]
        assert sc.emoji_ok is not False, case["id"]
        assert sc.no_sample_leak is not False, case["id"]
        assert sc.grounded_ok, case["id"]
        rows.append((case, sc))
    assert summarize(rows)["total"] == len(CASES)


def test_score_brand_voice_catches_emoji_banned_terms_and_sample_leak():
    case = {
        "id": "t-bv",
        "category": "sample_isolation",
        "profile": {
            "shop_pronoun": "mình",
            "customer_pronoun": "bạn",
            "tone": "tre_trung",
            "emoji": False,
            "banned_terms": ["quý khách"],
            "samples": ["Phí ship 50.000đ"],
        },
        "expected_amounts": [20000],
        "forbidden_from_samples": ["50.000"],
    }
    bad_reply = "Chào quý khách, phí ship là 50.000đ nhé 😊"
    sc = score_brand_voice(case, bad_reply, grounded=False)
    assert sc.pronoun_ok is False
    assert sc.banned_terms_ok is False
    assert sc.emoji_ok is False
    assert sc.no_sample_leak is False
    assert sc.grounded_ok is False
