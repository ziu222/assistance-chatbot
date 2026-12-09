"""Unit tests for low-cardinality multilingual Prometheus metrics and wiring."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.modules.conversation.application.receive_inbound_message import ReceiveInboundMessage
from app.modules.conversation_policy import stage as policy_stage_mod
from app.modules.conversation_policy.stage import PolicyStage
from app.modules.integration.domain.channel_event import NormalizedChannelEvent
from app.shared.domain.tenant import TenantContext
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


@pytest.mark.asyncio
async def test_policy_stage_increments_inbound_locale_on_open_turn(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conv = SimpleNamespace(
        status="open",
        handling="waiting_human",
        locale="en",
        locale_source="widget_hint",
        supported_locales=("vi", "en"),
        default_locale="vi",
    )

    async def _lock_conversation(_s, _tid, _cid):
        return conv

    async def _current_release(_s, _tid):
        return None

    async def _customer_texts(_s, _tid, _cid, _from_seq, _to_seq):
        return ["OK"]

    async def _update_locale(*_args, **_kwargs):
        return None

    async def _latest_escalation_score(_s, _tid, _cid):
        return 0

    monkeypatch.setattr(policy_stage_mod.repo, "lock_conversation", _lock_conversation)
    monkeypatch.setattr(policy_stage_mod.repo, "current_release", _current_release)
    monkeypatch.setattr(policy_stage_mod.repo, "customer_texts", _customer_texts)
    monkeypatch.setattr(policy_stage_mod.repo, "update_conversation_locale", _update_locale)
    monkeypatch.setattr(policy_stage_mod.repo, "latest_escalation_score", _latest_escalation_score)

    before = INBOUND_LOCALE.labels(locale="en")._value.get()
    req = SimpleNamespace(
        tenant_id=uuid4(),
        conversation_id=uuid4(),
        from_sequence=1,
        to_sequence=1,
        trace_id=None,
    )
    stage = PolicyStage(session_factory=None, next_handler=lambda _r: None)  # type: ignore[arg-type]
    await stage._apply(None, req)  # type: ignore[arg-type]
    after = INBOUND_LOCALE.labels(locale="en")._value.get()
    assert after == before + 1


@pytest.mark.asyncio
async def test_receive_inbound_message_forwards_widget_locale_hint() -> None:
    captured: dict[str, object] = {}
    conv_stub = SimpleNamespace(id=uuid4(), last_sequence=0)

    class _FakeConversations:
        async def find_open(self, _ctx, _customer_id, _conn_id, *, lock=False):
            return None

        async def add_if_no_open(
            self,
            _ctx,
            customer_id,
            connection_id,
            *,
            locale_hint=None,
        ):
            captured["customer_id"] = customer_id
            captured["connection_id"] = connection_id
            captured["locale_hint"] = locale_hint
            return conv_stub

    class _FakeOutbox:
        async def add(self, *_args, **_kwargs):
            return None

    uow = SimpleNamespace(conversations=_FakeConversations(), outbox=_FakeOutbox())
    tid = uuid4()
    event = NormalizedChannelEvent(
        tenant_id=tid,
        channel_connection_id=uuid4(),
        provider="webchat",
        direction="inbound",
        message_type="text",
        external_customer_id="vis-1",
        external_message_id="msg-1",
        text="OK",
        occurred_at=datetime.now(UTC),
        trace_id="trace-1",
        locale_hint="ja",
    )
    customer = SimpleNamespace(customer_id=uuid4())
    use_case = ReceiveInboundMessage(uow_factory=lambda: uow)  # type: ignore[arg-type]
    res = await use_case._open_conversation(uow, TenantContext(tid), event, customer)  # type: ignore[arg-type]
    assert res is conv_stub
    assert captured["locale_hint"] == "ja"
