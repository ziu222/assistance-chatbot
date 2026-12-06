"""Hàm thuần tổng hợp tín hiệu `order_confirmed` thành gợi ý chỉnh `OrderFlowConfig` (§4.3).

Không chứa I/O và không đọc nội dung tin nhắn khách — chỉ làm việc trên tên trường đã chiếu.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.modules.orders.domain.order_flow import FIELDS, LABELS, OrderFlowConfig

DEFAULT_WINDOW_DAYS = 7
MIN_CONFIRMED_SAMPLES = 5
SUGGESTION_RATIO_THRESHOLD = 0.6

LEARNABLE_CUSTOMER_FIELDS: tuple[str, ...] = ("name", "phone", "address", "delivery_time", "note")
PROTECTED_REQUIRED_FIELDS: frozenset[str] = frozenset({"product", "phone"})

SuggestionAction = Literal["add_field", "remove_field"]


@dataclass(frozen=True)
class ConfirmedOrderSignal:
    channel: str
    staff_edited: tuple[str, ...]
    missing_at_close: tuple[str, ...]
    filled_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class FlowLearningSuggestion:
    action: SuggestionAction
    field: str
    label: str
    count: int
    total: int
    ratio: float
    message: str


def build_flow_suggestions(
    signals: Sequence[ConfirmedOrderSignal],
    config: OrderFlowConfig,
    *,
    min_samples: int = MIN_CONFIRMED_SAMPLES,
    threshold: float = SUGGESTION_RATIO_THRESHOLD,
) -> list[FlowLearningSuggestion]:
    """Đề xuất thêm/bớt trường bắt buộc từ các phiếu `order_confirmed` gần đây."""
    total = len(signals)
    if total < min_samples:
        return []

    required = set(config.required_fields)
    out: list[FlowLearningSuggestion] = []

    for field in LEARNABLE_CUSTOMER_FIELDS:
        label = LABELS[field]
        if field not in required:
            # Nếu tín hiệu cũ chưa có `filled_fields`, tạm dựa vào `staff_edited`.
            count = sum(
                1
                for s in signals
                if field in s.staff_edited and (not s.filled_fields or field in s.filled_fields)
            )
            ratio = count / total
            if ratio >= threshold:
                out.append(
                    FlowLearningSuggestion(
                        action="add_field",
                        field=field,
                        label=label,
                        count=count,
                        total=total,
                        ratio=round(ratio, 4),
                        message=(
                            f"{count}/{total} đơn gần đây nhân viên phải bổ sung {label} — "
                            f"thêm '{field}' vào quy trình đặt hàng?"
                        ),
                    )
                )
        elif field not in PROTECTED_REQUIRED_FIELDS:
            count = sum(1 for s in signals if field in s.missing_at_close)
            ratio = count / total
            if ratio >= threshold:
                out.append(
                    FlowLearningSuggestion(
                        action="remove_field",
                        field=field,
                        label=label,
                        count=count,
                        total=total,
                        ratio=round(ratio, 4),
                        message=(
                            f"{count}/{total} đơn xác nhận bỏ trống {label} — "
                            f"bỏ bắt buộc '{field}'?"
                        ),
                    )
                )

    out.sort(key=lambda item: (-item.ratio, -item.count, item.action, item.field))
    return out


def apply_flow_suggestion(
    config: OrderFlowConfig, action: SuggestionAction, field: str
) -> OrderFlowConfig:
    """Áp dụng một gợi ý thêm/bớt trường vào bản sao `OrderFlowConfig` mới."""
    if field not in LEARNABLE_CUSTOMER_FIELDS:
        raise ValueError(f"Unsupported field for flow suggestion: {field}")

    current = set(config.required_fields)
    if action == "add_field":
        if field in current:
            raise ValueError(f"Field '{field}' is already required")
        updated_set = current | {field}
    elif action == "remove_field":
        if field in PROTECTED_REQUIRED_FIELDS:
            raise ValueError(f"Field '{field}' cannot be removed from required fields")
        if field not in current:
            raise ValueError(f"Field '{field}' is not currently required")
        updated_set = current - {field}
    else:
        raise ValueError(f"Unsupported suggestion action: {action}")

    ordered = [f for f in FIELDS if f in updated_set]
    return OrderFlowConfig.model_validate(config.model_dump() | {"required_fields": ordered})
