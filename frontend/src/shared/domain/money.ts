/**
 * Pure domain helpers for LLM micro-USD budgets and ISO-4217 currency formatting.
 * Mirrors `backend/src/app/shared/domain/budget.py` & `currency.py`.
 */

export const MICRO_PER_USD = 1_000_000;

export type BudgetStatus = "unlimited" | "healthy" | "warning" | "exhausted";

export interface BudgetSummary {
  capMicro: number;
  spentMicro: number;
  remainingMicro: number;
  utilizationPct: number;
  status: BudgetStatus;
}

export function microToUsd(micro: number): number {
  if (!Number.isFinite(micro) || micro <= 0) return 0;
  return Math.round((micro / MICRO_PER_USD) * 100) / 100;
}

export function usdToMicro(usdInput: string | number): number | null {
  const num = typeof usdInput === "number" ? usdInput : Number(usdInput.trim());
  if (!Number.isFinite(num) || num < 0) return null;
  return Math.round(num * MICRO_PER_USD);
}

export function formatUsdFromMicro(micro: number): string {
  const usd = microToUsd(micro);
  return `$${usd.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function evaluateBudgetHealth(
  capMicro: number,
  spentMicro = 0,
  warningThresholdPct = 80,
): BudgetSummary {
  const safeCap = Math.max(0, Math.round(capMicro));
  const safeSpent = Math.max(0, Math.round(spentMicro));
  if (safeCap === 0) {
    return {
      capMicro: 0,
      spentMicro: safeSpent,
      remainingMicro: 0,
      utilizationPct: 0,
      status: "unlimited",
    };
  }
  const remainingMicro = Math.max(0, safeCap - safeSpent);
  const rawPct = (safeSpent / safeCap) * 100;
  const utilizationPct = Math.min(100, Math.round(rawPct * 10) / 10);
  let status: BudgetStatus = "healthy";
  if (safeSpent >= safeCap) status = "exhausted";
  else if (utilizationPct >= warningThresholdPct) status = "warning";

  return { capMicro: safeCap, spentMicro: safeSpent, remainingMicro, utilizationPct, status };
}

const ZERO_DECIMAL_CURRENCIES = new Set(["VND", "JPY"]);

export function formatMinorCurrency(amountMinor: number, currency = "VND"): string {
  const code = currency.trim().toUpperCase();
  const sign = amountMinor < 0 ? "-" : "";
  const abs = Math.abs(amountMinor);

  if (code === "VND") {
    return `${sign}${new Intl.NumberFormat("vi-VN").format(abs)}₫`;
  }
  if (ZERO_DECIMAL_CURRENCIES.has(code)) {
    const sym = code === "JPY" ? "¥" : `${code} `;
    return `${sign}${sym}${new Intl.NumberFormat("en-US").format(abs)}`;
  }
  const major = abs / 100;
  const symbolMap: Record<string, string> = { USD: "$", EUR: "€", SGD: "S$", THB: "฿" };
  const sym = symbolMap[code] ?? `${code} `;
  return `${sign}${sym}${major.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
