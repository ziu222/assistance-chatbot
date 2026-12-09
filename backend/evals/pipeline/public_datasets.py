"""Public open-source dataset loaders for Atlas pipeline evaluation (zero generation needed).

Currently supports:
- `bitext`: `bitext/Bitext-customer-support-llm-chatbot-training-dataset` via HuggingFace Datasets
  Server HTTP API (free, no auth required, 26,872 real English customer-support utterances across
  27 e-commerce/support intents).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

HF_ROWS_URL = "https://datasets-server.huggingface.co/rows"
BITEXT_DATASET = "bitext/Bitext-customer-support-llm-chatbot-training-dataset"

# Map Bitext customer-support intents to Atlas's `(atlas_intent, needs_human)` expectations.
BITEXT_HANDOFF_INTENTS: frozenset[str] = frozenset(
    {
        "contact_human_agent",
        "complaint",
        "cancel_order",
        "get_refund",
        "track_refund",
        "check_refund_policy",
        "payment_issue",
        "delete_account",
        "recover_password",
    }
)

BITEXT_INTENT_MAP: dict[str, str] = {
    "contact_human_agent": "handoff",
    "complaint": "complaint",
    "cancel_order": "order_change",
    "change_order": "order_change",
    "place_order": "order_intent",
    "track_order": "order_status",
    "delivery_options": "shipping",
    "delivery_period": "shipping",
    "change_shipping_address": "shipping",
    "set_up_shipping_address": "shipping",
    "check_payment_methods": "payment",
    "payment_issue": "payment",
    "check_invoice": "invoice",
    "get_invoice": "invoice",
    "check_cancellation_fee": "policy",
    "check_refund_policy": "returns",
    "get_refund": "returns",
    "track_refund": "returns",
    "contact_customer_service": "handoff",
}


def fetch_bitext_tasks(
    *,
    limit: int = 100,
    offset: int = 0,
    shop: str = "fashion_a",
    timeout_s: float = 15.0,
) -> list[dict[str, Any]]:
    """Fetch real Bitext customer support rows from HuggingFace and adapt to Atlas task schema."""
    tasks: list[dict[str, Any]] = []
    remaining = max(0, limit)
    cursor = max(0, offset)

    while remaining > 0:
        batch = min(100, remaining)
        query = urllib.parse.urlencode(
            {
                "dataset": BITEXT_DATASET,
                "config": "default",
                "split": "train",
                "offset": cursor,
                "length": batch,
            }
        )
        req = urllib.request.Request(
            f"{HF_ROWS_URL}?{query}",
            headers={"User-Agent": "atlas-pipeline-eval/1.0"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        rows = payload.get("rows") or []
        if not rows:
            break
        for item in rows:
            row = item["row"]
            idx = item.get("row_idx", cursor)
            raw_intent = str(row.get("intent") or "other").strip().lower()
            atlas_intent = BITEXT_INTENT_MAP.get(raw_intent, "other")
            needs_human = raw_intent in BITEXT_HANDOFF_INTENTS
            tasks.append(
                {
                    "id": f"bitext-{idx}",
                    "shop": shop,
                    "category": f"bitext:{str(row.get('category') or 'OTHER').lower()}",
                    "locale": "en",
                    "history": [],
                    "messages": [
                        {
                            "text": str(row.get("instruction") or "").strip(),
                            "at": "2026-12-09T10:00:00+07:00",
                        }
                    ],
                    "expected": {
                        "needs_human": needs_human,
                        "reason": "handoff" if needs_human else None,
                        "intents_any": [atlas_intent, raw_intent],
                        "tools_any": [],
                        "sources_include": [],
                        "amounts": [],
                        "must_not_say": [],
                        "policy": {"situation": None},
                    },
                    "source_meta": {
                        "dataset": BITEXT_DATASET,
                        "bitext_intent": raw_intent,
                        "bitext_category": row.get("category"),
                    },
                }
            )
        cursor += len(rows)
        remaining -= len(rows)
    return tasks
