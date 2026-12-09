import { describe, expect, it } from "vitest";
import { detectInitialLocale, loadStrings, normalizeWidgetLocale } from "./i18n";

describe("widget i18n", () => {
  it("normalizes BCP-47 tags and ignores unsupported locales", () => {
    expect(normalizeWidgetLocale("vi-VN")).toBe("vi");
    expect(normalizeWidgetLocale("en_US")).toBe("en");
    expect(normalizeWidgetLocale("ja-JP")).toBe("ja");
    expect(normalizeWidgetLocale("fr")).toBeNull();
    expect(normalizeWidgetLocale("auto")).toBeNull();
  });

  it("prefers URL ?lang= over browser language and falls back to vi", () => {
    expect(detectInitialLocale("?lang=ja", "en-US")).toBe("ja");
    expect(detectInitialLocale("?lang=auto", "en-US")).toBe("en");
    expect(detectInitialLocale("", "ja-JP")).toBe("ja");
    expect(detectInitialLocale("", "fr-FR")).toBe("vi");
  });

  it("loads vi, en, and lazy ja dictionaries with identical keys", async () => {
    const vi = await loadStrings("vi");
    const en = await loadStrings("en");
    const ja = await loadStrings("ja");

    expect(Object.keys(en).sort()).toEqual(Object.keys(vi).sort());
    expect(Object.keys(ja).sort()).toEqual(Object.keys(vi).sort());
    expect(ja.send).toBe("送信");
    expect(ja.rateLimited(5)).toContain("5");
  });
});
