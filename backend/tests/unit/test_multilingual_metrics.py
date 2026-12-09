"""Unit tests for low-cardinality multilingual Prometheus metrics."""

from __future__ import annotations

from app.shared.infrastructure.metrics import (
    INBOUND_LOCALE,
    RETRIEVAL_REQUESTS,
    SEND_GATE_BLOCKED,
    locale_metric_label,
)


def test_locale_metric_label_bounds_cardinality() -> None:
    assert locale_metric_label("vi") == "vi"
    assert locale_metric_label("en-US") == "en"
    assert locale_metric_label("ja-JP") == "ja"
    # Unregistered or malformed locales MUST collapse to "other" to prevent series explosion.
    assert locale_metric_label("fr") == "other"
    assert locale_metric_label("de-DE") == "other"
    assert locale_metric_label("") == "other"
    assert locale_metric_label(None) == "other"


def test_multilingual_counters_accept_expected_labels() -> None:
    INBOUND_LOCALE.labels(locale=locale_metric_label("en")).inc()
    SEND_GATE_BLOCKED.labels(reason="locale_not_enabled").inc()
    SEND_GATE_BLOCKED.labels(reason="locale_pack_missing").inc()
    RETRIEVAL_REQUESTS.labels(mode="trgm_only").inc()
