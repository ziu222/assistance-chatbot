import { describe, expect, it } from "vitest";
import { AUTOMATION_STATUS_META, BOTTLENECK_META, DIAGNOSTIC_REASON_TEXT } from "./model";

describe("service-desk diagnostics model (Phase B6)", () => {
  it("defines human-readable text for every marketplace governance reason", () => {
    expect(DIAGNOSTIC_REASON_TEXT.channel_capped_to_learning).toContain("Learning");
    expect(DIAGNOSTIC_REASON_TEXT.provider_auth_expired).toContain("token");
    expect(DIAGNOSTIC_REASON_TEXT.marketplace_link_restricted).toContain("domain");
    expect(DIAGNOSTIC_REASON_TEXT.duplicate_reply_24h).toContain("24 giờ");
  });

  it("maps bottleneck and automation status metadata cleanly", () => {
    expect(BOTTLENECK_META.budget.tone).toBe("warn");
    expect(BOTTLENECK_META.channel_policy.tone).toBe("info");
    expect(AUTOMATION_STATUS_META.active_learning.tone).toBe("info");
  });
});
