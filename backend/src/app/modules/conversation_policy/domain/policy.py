"""Tầng chính sách hội thoại: quyết định ai được nói và nói gì, trước agent (bước 2 §12.2).

`decide` là hàm thuần: cùng cấu hình + trạng thái + thời điểm ⇒ cùng quyết định. Worker và trình
mô phỏng của chủ shop gọi đúng hàm này. Chủ shop không thấy "rule": họ chỉ bật/tắt một bộ tình
huống cố định, viết nội dung và chọn bot có tư vấn tiếp hay không. Ưu tiên nằm trong code.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.agent_runtime.signals import Sensitivity
from app.modules.conversation_policy.domain.hours import (
    BusinessHours,
    format_next_open,
    is_open,
    is_paused,
    next_open,
)
from app.modules.knowledge.domain.text import fold
from app.shared.domain.locale_pack import DEFAULT_LOCALE
from app.shared.domain.locale_rules import match_handoff_phrase
from app.shared.domain.localized_text import (
    LocalizedText,
    iter_localized_values,
    resolve_localized_text,
    validate_localized_text,
)

Handling = Literal["bot", "waiting_human", "human"]
Situation = Literal["paused", "after_hours", "welcome", "handoff_ack"]
VARIABLES = frozenset({"shop_name", "next_open"})
_VAR = re.compile(r"\{([^{}]*)\}")


def _validate_policy_text(
    value: LocalizedText, *, enabled: bool, empty_error: str
) -> LocalizedText:
    validated = validate_localized_text(
        value,
        max_length=500,
        allow_none=False,
        require_non_empty=False,
        field_name="text",
    )
    assert validated is not None
    values = iter_localized_values(validated)
    if enabled:
        if not values or not any(v.strip() for v in values):
            raise ValueError(empty_error)
        if isinstance(validated, dict) and any(not v.strip() for v in values):
            raise ValueError(empty_error)
    for text in values:
        unknown = set(_VAR.findall(text)) - VARIABLES
        if unknown:
            raise ValueError(f"unknown variables: {', '.join(sorted(unknown))}")
    return validated


class HandoffAckConfig(BaseModel):
    """Tin tự động xác nhận khi hội thoại chuyển sang nhân viên (không cần trường `next`)."""

    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    text: LocalizedText = ""

    @model_validator(mode="after")
    def _check(self) -> "HandoffAckConfig":
        self.text = _validate_policy_text(
            self.text, enabled=self.enabled, empty_error="enabled handoff_ack needs a text"
        )
        return self


class SituationConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool = False
    text: LocalizedText = ""
    next: Literal["bot", "waiting_human"] = "bot"  # sau tin này: bot tư vấn hay chờ người

    @model_validator(mode="after")
    def _check(self) -> "SituationConfig":
        self.text = _validate_policy_text(
            self.text, enabled=self.enabled, empty_error="enabled situation needs a text"
        )
        return self


class WelcomeConfig(SituationConfig):
    gap_hours: int = Field(default=24, ge=1, le=720)  # khách quay lại sau bao lâu thì chào lại


class PolicyConfig(BaseModel):
    """Nội dung của một `policy_release` (bất biến sau khi lưu)."""

    model_config = ConfigDict(extra="forbid")
    hours: BusinessHours | None = None  # None = chưa khai báo giờ ⇒ coi như luôn mở
    paused: SituationConfig = Field(default_factory=SituationConfig)
    after_hours: SituationConfig = Field(default_factory=SituationConfig)
    welcome: WelcomeConfig = Field(default_factory=WelcomeConfig)
    handoff_ack: HandoffAckConfig = Field(default_factory=HandoffAckConfig)
    # Chủ đề shop đánh dấu "luôn cần nhân viên" (vd "đổi size", "bảo hành"): khớp ⇒ mở ticket.
    handoff_topics: list[Annotated[str, Field(min_length=2, max_length=50)]] = Field(
        default_factory=list, max_length=30
    )
    # Độ nhạy phát hiện khách cần người (2.10). Hiện CHỈ dùng để xem số đo, chưa điều khiển gì.
    escalation_sensitivity: Sensitivity = "low"


@dataclass(frozen=True)
class PolicyState:
    handling: Handling
    is_new_conversation: bool  # cụm tin này chứa tin đầu tiên của hội thoại
    prev_message_at: datetime | None  # tin gần nhất TRƯỚC cụm này
    last_sent: Mapping[Situation, datetime]  # lần gần nhất mỗi tình huống được chọn


@dataclass(frozen=True)
class Decision:
    situation: Situation | None
    text: str | None  # đã thay biến; None nếu không có tin tự động
    set_handling: Handling | None  # None = giữ nguyên
    run_agent: bool


def _applies(cfg: PolicyConfig, state: PolicyState, now: datetime) -> Situation | None:
    hours, gap = cfg.hours, timedelta(hours=cfg.welcome.gap_hours)
    last = state.last_sent
    if hours is not None and is_paused(hours, now):
        # ponytail: "một lần mỗi lần tạm nghỉ" xấp xỉ bằng khoảng chào lại; lưu thời điểm bật
        # tạm nghỉ nếu shop tạm nghỉ hai lần sát nhau.
        sent = last.get("paused")
        return "paused" if sent is None or now - sent >= gap else None
    if hours is not None and not is_open(hours, now):
        sent = last.get("after_hours")
        if sent is not None:  # đã báo trong lần đóng cửa này (tới khi mở lại)
            reopen = next_open(hours, sent)
            if reopen is None or now < reopen:
                return None
        return "after_hours"
    returning = state.prev_message_at is not None and now - state.prev_message_at >= gap
    if state.is_new_conversation or returning:
        sent = last.get("welcome")
        return "welcome" if sent is None or now - sent >= gap else None
    return None


_REOPEN_FALLBACK: dict[str, str] = {
    "vi": "khi shop mở cửa lại",
    "en": "when the shop reopens",
    "ja": "営業再開後",
}


def render(
    text: str,
    *,
    shop_name: str,
    hours: BusinessHours | None,
    now: datetime,
    locale: str | None = None,
) -> str:
    if hours:
        nxt = format_next_open(hours, next_open(hours, now), now)
    else:
        nxt = _REOPEN_FALLBACK.get(
            (locale or DEFAULT_LOCALE).split("-")[0].lower(), _REOPEN_FALLBACK["vi"]
        )
    return text.replace("{shop_name}", shop_name).replace("{next_open}", nxt)


def decide(
    cfg: PolicyConfig,
    state: PolicyState,
    now: datetime,
    *,
    shop_name: str,
    locale: str | None = None,
    default_locale: str = DEFAULT_LOCALE,
) -> Decision:
    """Tối đa MỘT tin tự động mỗi lượt: tình huống ưu tiên cao nhất đang áp dụng thắng."""
    if state.handling != "bot":
        return Decision(None, None, None, False)
    situation = _applies(cfg, state, now)
    if situation is None:
        return Decision(None, None, None, True)
    conf: SituationConfig = getattr(cfg, situation)
    if not conf.enabled:
        # Tình huống áp dụng nhưng shop tắt: không chào, bot tư vấn như thường. Không rơi xuống
        # tình huống thấp hơn (ngoài giờ mà tắt câu ngoài giờ thì cũng không gửi câu chào).
        return Decision(None, None, None, True)
    resolved = resolve_localized_text(conf.text, locale=locale, default_locale=default_locale) or ""
    text = render(
        resolved, shop_name=shop_name, hours=cfg.hours, now=now, locale=locale or default_locale
    )
    if conf.next == "waiting_human":
        return Decision(situation, text, "waiting_human", False)
    return Decision(situation, text, None, True)


def render_handoff_ack(
    cfg: PolicyConfig,
    now: datetime,
    *,
    shop_name: str,
    locale: str | None = None,
    default_locale: str = DEFAULT_LOCALE,
) -> str | None:
    """Câu xác nhận chuyển nhân viên đã thay biến; None nếu shop chưa bật."""
    if not cfg.handoff_ack.enabled:
        return None
    resolved = (
        resolve_localized_text(cfg.handoff_ack.text, locale=locale, default_locale=default_locale)
        or ""
    )
    return render(
        resolved, shop_name=shop_name, hours=cfg.hours, now=now, locale=locale or default_locale
    )


def suggested_config() -> PolicyConfig:
    """Bản điền sẵn cho shop chưa cấu hình (onboarding). Chưa có hiệu lực tới khi chủ shop lưu."""
    day = [(time(8), time(21))]
    return PolicyConfig(
        hours=BusinessHours(weekly={d: day for d in ("mon", "tue", "wed", "thu", "fri", "sat")}),
        paused=SituationConfig(
            enabled=True,
            text="Dạ {shop_name} đang tạm nghỉ, shop sẽ trả lời bạn từ {next_open} ạ.",
        ),
        after_hours=SituationConfig(
            enabled=True,
            text="Dạ {shop_name} chào bạn! Shop đã hết giờ làm việc, mở lại lúc {next_open}. "
            "Em vẫn có thể giải đáp nhanh vài câu hỏi cho bạn ạ.",
        ),
        welcome=WelcomeConfig(
            enabled=True, text="Dạ {shop_name} chào bạn ạ! Bạn cần shop hỗ trợ gì ạ?"
        ),
        handoff_ack=HandoffAckConfig(
            enabled=True,
            text="Dạ {shop_name} đã chuyển yêu cầu của bạn tới nhân viên, shop sẽ phản hồi sớm "
            "nhất ạ.",
        ),
    )


HandoffSource = Literal["phrase", "topic"]


def detect_handoff(
    cfg: PolicyConfig, customer_texts: list[str], *, locale: str | None = None
) -> tuple[HandoffSource, str] | None:
    """Tín hiệu XÁC ĐỊNH đòi gặp người (§12.7): cụm từ cố định theo `LocalePack`, rồi chủ đề shop.
    Trả (nguồn, cụm đã khớp). Tín hiệu hành vi/ngữ nghĩa không nằm ở đây (2.10, chỉ ghi)."""
    phrase = match_handoff_phrase(customer_texts, locale=locale)
    if phrase is not None:
        return "phrase", phrase
    text = " ".join(fold(t) for t in customer_texts)
    for topic in cfg.handoff_topics:
        if fold(topic) in text:
            return "topic", topic
    return None
