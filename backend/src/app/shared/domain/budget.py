"""Value object ngân sách LLM theo đơn vị micro-USD (`1 USD = 1_000_000 micro_usd`).

Hàm thuần không phụ thuộc I/O; dùng `Decimal` để tránh sai số dấu phẩy động khi nhập/hiển thị.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

MICRO_PER_USD = 1_000_000
_MICRO_DEC = Decimal(MICRO_PER_USD)

BudgetStatus = Literal["unlimited", "healthy", "warning", "exhausted"]


@dataclass(frozen=True)
class MicroUsdBudget:
    """Ngân sách chi phí AI theo ngày tính bằng micro-USD."""

    cap_micro: int
    spent_micro: int = 0
    warning_threshold_pct: int = 80

    def __post_init__(self) -> None:
        if self.cap_micro < 0:
            raise ValueError("cap_micro must be >= 0")
        if self.spent_micro < 0:
            raise ValueError("spent_micro must be >= 0")
        if not 1 <= self.warning_threshold_pct <= 100:
            raise ValueError("warning_threshold_pct must be between 1 and 100")

    @classmethod
    def from_usd(cls, cap_usd: str | int | float | Decimal, spent_micro: int = 0) -> MicroUsdBudget:
        try:
            dec = Decimal(str(cap_usd).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid USD amount: {cap_usd!r}") from exc
        if dec.is_nan() or dec.is_infinite() or dec < 0:
            raise ValueError(f"USD cap must be a finite non-negative number: {cap_usd!r}")
        cap_micro = int((dec * _MICRO_DEC).to_integral_value(rounding=ROUND_HALF_UP))
        return cls(cap_micro=cap_micro, spent_micro=spent_micro)

    @property
    def is_unlimited(self) -> bool:
        return self.cap_micro == 0

    @property
    def remaining_micro(self) -> int:
        if self.is_unlimited:
            return 0
        return max(0, self.cap_micro - self.spent_micro)

    @property
    def utilization_pct(self) -> float:
        if self.is_unlimited:
            return 0.0
        pct = (Decimal(self.spent_micro) / Decimal(self.cap_micro)) * Decimal(100)
        return float(min(pct, Decimal(100)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))

    @property
    def status(self) -> BudgetStatus:
        if self.is_unlimited:
            return "unlimited"
        if self.spent_micro >= self.cap_micro:
            return "exhausted"
        if self.utilization_pct >= self.warning_threshold_pct:
            return "warning"
        return "healthy"

    @property
    def is_exhausted(self) -> bool:
        return self.status == "exhausted"

    @property
    def cap_usd(self) -> Decimal:
        return (Decimal(self.cap_micro) / _MICRO_DEC).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    @property
    def spent_usd(self) -> Decimal:
        return (Decimal(self.spent_micro) / _MICRO_DEC).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    def format_cap_usd(self) -> str:
        return f"${self.cap_usd:,.2f}"

    def format_spent_usd(self) -> str:
        return f"${self.spent_usd:,.2f}"
