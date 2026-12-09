import { describe, expect, it } from "vitest";
import { formatTime } from "./format";

describe("formatTime", () => {
  it("formats same-day timestamps and falls back across locales", () => {
    const now = new Date("2026-12-09T12:00:00Z");
    const sameDay = "2026-12-09T08:30:00Z";
    const prevDay = "2026-12-05T08:30:00Z";

    expect(formatTime(null, now, "en")).toBe("");
    expect(formatTime(sameDay, now, "vi")).toMatch(/\d{1,2}:\d{2}/);
    expect(formatTime(sameDay, now, "en")).toMatch(/\d{1,2}:\d{2}/);
    expect(formatTime(sameDay, now, "ja")).toMatch(/\d{1,2}:\d{2}/);
    expect(formatTime(prevDay, now, "en")).toMatch(/\d{2}\/\d{2}/);
  });
});
