import { describe, expect, it } from "vitest";
import { formatLocaleBadge, MESSAGES, normalizeUiLocale } from "./index";

describe("frontend i18n", () => {
  it("normalizes supported UI locales and falls back to vi", () => {
    expect(normalizeUiLocale("vi")).toBe("vi");
    expect(normalizeUiLocale("en-US")).toBe("en");
    expect(normalizeUiLocale("ja_JP")).toBe("ja");
    expect(normalizeUiLocale("fr")).toBe("vi");
    expect(normalizeUiLocale(null)).toBe("vi");
  });

  it("formats uppercase conversation locale badges", () => {
    expect(formatLocaleBadge("en-US")).toBe("EN");
    expect(formatLocaleBadge("vi")).toBe("VI");
    expect(formatLocaleBadge("ja")).toBe("JA");
    expect(formatLocaleBadge(null)).toBeNull();
    expect(formatLocaleBadge("")).toBeNull();
  });

  it("keeps identical translation keys across vi, en, and ja", () => {
    const baseSections = Object.keys(MESSAGES.vi).sort();
    for (const code of ["en", "ja"] as const) {
      expect(Object.keys(MESSAGES[code]).sort()).toEqual(baseSections);
      for (const section of baseSections) {
        const key = section as keyof typeof MESSAGES.vi;
        expect(Object.keys(MESSAGES[code][key]).sort()).toEqual(Object.keys(MESSAGES.vi[key]).sort());
      }
    }
  });
});
