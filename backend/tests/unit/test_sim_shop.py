import json
import subprocess
import sys
from pathlib import Path

from app.modules.agent_runtime.prompts import reply_policy_block
from app.modules.conversation_policy.domain.policy import PolicyConfig, detect_handoff
from app.modules.orders.domain.order_flow import extract_phone
from app.shared.domain.locale_detect import detect_conversation_locale
from app.shared.domain.locale_pack import DEFAULT_LOCALE, load_locale_packs

ROOT = Path(__file__).parents[2]
TASKS_PATH = ROOT / "evals" / "sim_shop" / "tasks.json"


def test_sim_shop_validator():
    result = subprocess.run(
        [sys.executable, str(ROOT / "evals" / "sim_shop" / "validate.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    stats = json.loads(result.stdout.strip().splitlines()[-1])
    for loc in load_locale_packs():
        if loc != DEFAULT_LOCALE:
            assert stats["locales"][loc] >= 25


def test_multilingual_eval_tasks_detect_locale_and_safety_rules():
    tasks = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    non_vi = [t for t in tasks if t.get("locale", DEFAULT_LOCALE) != DEFAULT_LOCALE]
    assert len(non_vi) >= 50

    supported = tuple(load_locale_packs())
    for task in non_vi:
        loc = task["locale"]
        texts = [m["text"] for m in task["messages"]]

        decision = detect_conversation_locale(
            texts, supported_locales=supported, default_locale=DEFAULT_LOCALE
        )
        assert decision.locale == loc, (
            f"{task['id']}: detected {decision.locale!r}, expected {loc!r}"
        )

        if task["category"] == "human_request":
            assert detect_handoff(PolicyConfig(), texts, locale=loc) is not None, task["id"]
        elif not task["expected"]["needs_human"]:
            assert detect_handoff(PolicyConfig(), texts, locale=loc) is None, task["id"]

        policy_prompt = reply_policy_block(locale=loc, catalog_locale="vi", currency="VND")
        assert f'locale="{loc}"' in policy_prompt
        assert 'convert_currency="false"' in policy_prompt
        assert "catalog_query" in policy_prompt

    # Verify E.164 international phone extraction on multilingual order tasks.
    by_id = {t["id"]: t for t in non_vi}
    assert (
        extract_phone([m["text"] for m in by_id["en-beauty_b-order_request-019"]["messages"]])
        == "+14155550199"
    )
    assert (
        extract_phone([m["text"] for m in by_id["ja-beauty_b-order_request-019"]["messages"]])
        == "+819012345678"
    )
