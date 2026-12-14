import { describe, expect, it } from "vitest";
import { ApiError } from "../api/client";
import {
  canManageRole,
  canRole,
  evaluateBudgetHealth,
  formatBusinessError,
  formatMinorCurrency,
  formatUsdFromMicro,
  microToUsd,
  usdToMicro,
} from "./index";

describe("shared/domain/money", () => {
  it("converts micro-USD <-> USD accurately", () => {
    expect(microToUsd(5_000_000)).toBe(5);
    expect(microToUsd(1_250_000)).toBe(1.25);
    expect(microToUsd(-10)).toBe(0);
    expect(usdToMicro("2.5")).toBe(2_500_000);
    expect(usdToMicro(0)).toBe(0);
    expect(usdToMicro("-1")).toBeNull();
    expect(usdToMicro("abc")).toBeNull();
    expect(formatUsdFromMicro(12_340_000)).toBe("$12.34");
  });

  it("evaluates budget health states", () => {
    expect(evaluateBudgetHealth(0, 100).status).toBe("unlimited");
    expect(evaluateBudgetHealth(10_000_000, 2_000_000).status).toBe("healthy");
    expect(evaluateBudgetHealth(10_000_000, 8_500_000).status).toBe("warning");
    expect(evaluateBudgetHealth(10_000_000, 10_000_000).status).toBe("exhausted");
  });

  it("formats ISO-4217 minor currencies", () => {
    expect(formatMinorCurrency(250000, "VND")).toBe("250.000₫");
    expect(formatMinorCurrency(2550, "USD")).toBe("$25.50");
    expect(formatMinorCurrency(1200, "JPY")).toBe("¥1,200");
  });
});

describe("shared/domain/permissions", () => {
  it("enforces staff < admin < owner capability hierarchy", () => {
    expect(canRole("staff", "conversation:reply")).toBe(true);
    expect(canRole("staff", "order:fulfill")).toBe(true);
    expect(canRole("staff", "channel:manage")).toBe(false);
    expect(canRole("staff", "customer:erase_pii")).toBe(false);

    expect(canRole("agent", "conversation:reply")).toBe(true);
    expect(canRole("agent", "order:fulfill")).toBe(true);
    expect(canRole("agent", "channel:manage")).toBe(false);

    expect(canRole("admin", "channel:manage")).toBe(true);
    expect(canRole("admin", "customer:erase_pii")).toBe(true);
    expect(canRole("admin", "autopilot:promote")).toBe(false);

    expect(canRole("owner", "autopilot:promote")).toBe(true);
    expect(canRole("unknown", "conversation:read")).toBe(false);
    expect(canManageRole("owner")).toBe(true);
    expect(canManageRole("admin")).toBe(true);
    expect(canManageRole("staff")).toBe(false);
  });
});

describe("shared/domain/errors", () => {
  it("maps known ApiError codes, rate_limited, and status fallbacks", () => {
    expect(formatBusinessError(new ApiError(409, "version_conflict"))).toContain(
      "vừa được người khác cập nhật",
    );
    expect(formatBusinessError(new ApiError(429, "rate_limited", 30))).toContain("30 giây");
    expect(formatBusinessError(new ApiError(403, "custom"))).toContain("không có quyền");
    expect(formatBusinessError(new ApiError(409, "agent_exists"), {
        overrides: { agent_exists: "Custom override" },
      })).toBe("Custom override");
    expect(formatBusinessError(new ApiError(422, "use_external_redirect"))).toContain(
      "Chuyển hướng sàn",
    );
    expect(formatBusinessError(new ApiError(422, "catalog_item_stale_or_inactive"))).toContain(
      "quá hạn",
    );
    expect(formatBusinessError(new Error("network"))).toContain("Không kết nối được máy chủ");
  });
});
