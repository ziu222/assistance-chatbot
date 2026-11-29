import { describe, expect, it } from "vitest";
import {
  buildEmbedSnippet,
  channelApiErrorMessage,
  parseOriginsInput,
  validateMessengerCreate,
  validateMessengerRotate,
} from "./form";

describe("validateMessengerCreate", () => {
  const valid = {
    page_id: "1234567890",
    page_access_token: "EAAGm0PX4ZCpsBA-valid-token",
    app_secret: "secret_12345",
    verify_token: "verify_12345",
  };

  it("trims whitespace and accepts valid credentials", () => {
    const res = validateMessengerCreate({
      page_id: "  page.123_abc-1  ",
      page_access_token: "  EAAGm0PX4ZCpsBA-valid-token  ",
      app_secret: "  secret_12345 ",
      verify_token: " verify_12345 ",
    });
    expect(res).toEqual({
      ok: true,
      data: {
        page_id: "page.123_abc-1",
        page_access_token: "EAAGm0PX4ZCpsBA-valid-token",
        app_secret: "secret_12345",
        verify_token: "verify_12345",
      },
    });
  });

  it("rejects empty or malformed page_id", () => {
    const empty = validateMessengerCreate({ ...valid, page_id: "   " });
    expect(empty.ok).toBe(false);
    if (!empty.ok) expect(empty.fields.page_id).toBeTruthy();

    const spaced = validateMessengerCreate({ ...valid, page_id: "page 123" });
    expect(spaced.ok).toBe(false);
    if (!spaced.ok) expect(spaced.fields.page_id).toBeTruthy();

    const tooLong = validateMessengerCreate({ ...valid, page_id: "a".repeat(129) });
    expect(tooLong.ok).toBe(false);
    if (!tooLong.ok) expect(tooLong.fields.page_id).toBeTruthy();
  });

  it("rejects empty, short, oversized, or control-char secrets", () => {
    const emptyPat = validateMessengerCreate({ ...valid, page_access_token: "" });
    expect(emptyPat.ok).toBe(false);
    if (!emptyPat.ok) expect(emptyPat.fields.page_access_token).toBeTruthy();

    const shortSecret = validateMessengerCreate({ ...valid, app_secret: "1234567" });
    expect(shortSecret.ok).toBe(false);
    if (!shortSecret.ok) expect(shortSecret.fields.app_secret).toBeTruthy();

    const longVerify = validateMessengerCreate({ ...valid, verify_token: "x".repeat(1025) });
    expect(longVerify.ok).toBe(false);
    if (!longVerify.ok) expect(longVerify.fields.verify_token).toBeTruthy();

    const controlChar = validateMessengerCreate({ ...valid, verify_token: "valid_12\n34" });
    expect(controlChar.ok).toBe(false);
    if (!controlChar.ok) expect(controlChar.fields.verify_token).toBeTruthy();
  });
});

describe("validateMessengerRotate", () => {
  it("requires at least one secret field", () => {
    const res = validateMessengerRotate({
      page_access_token: "",
      app_secret: "",
      verify_token: "",
    });
    expect(res.ok).toBe(false);
    if (!res.ok) expect(res.message).toBeTruthy();

    const empty = validateMessengerRotate({});
    expect(empty.ok).toBe(false);
  });

  it("rejects whitespace-only or too-short provided fields", () => {
    const ws = validateMessengerRotate({ page_access_token: "   " });
    expect(ws.ok).toBe(false);
    if (!ws.ok) expect(ws.fields.page_access_token).toBeTruthy();

    const short = validateMessengerRotate({ app_secret: "short" });
    expect(short.ok).toBe(false);
    if (!short.ok) expect(short.fields.app_secret).toBeTruthy();
  });

  it("accepts partial rotation and omits untouched fields", () => {
    const single = validateMessengerRotate({
      page_access_token: "  new_page_access_token_123  ",
      app_secret: "",
      verify_token: "",
    });
    expect(single).toEqual({
      ok: true,
      data: { page_access_token: "new_page_access_token_123" },
    });

    const pair = validateMessengerRotate({
      app_secret: "new_app_secret_99",
      verify_token: "new_verify_token_99",
    });
    expect(pair).toEqual({
      ok: true,
      data: { app_secret: "new_app_secret_99", verify_token: "new_verify_token_99" },
    });
  });
});

describe("channelApiErrorMessage", () => {
  it("maps known API error codes to clear Vietnamese messages", () => {
    const codes = ["channel_exists", "credentials_key_missing", "invalid_request", "not_found"];
    const messages = codes.map((c) => channelApiErrorMessage(c));
    for (const msg of messages) {
      expect(msg.length).toBeGreaterThan(10);
    }
    expect(new Set(messages).size).toBe(codes.length);
  });

  it("returns a safe Vietnamese fallback for unknown error codes", () => {
    expect(channelApiErrorMessage("unknown_error")).toBeTruthy();
  });

  it("parses and validates webchat origins and builds embed snippet", () => {
    expect(parseOriginsInput("https://Shop.vn/\nhttp://localhost:5500")).toEqual({
      ok: true,
      origins: ["https://shop.vn", "http://localhost:5500"],
    });
    expect(parseOriginsInput("https://shop.vn/path").ok).toBe(false);
    expect(parseOriginsInput("   ").ok).toBe(false);
    expect(buildEmbedSnippet("https://chat.atlas.vn/", "wc_abc123")).toBe(
      '<script src="https://chat.atlas.vn/widget/loader.js" data-key="wc_abc123" async></script>',
    );
  });
});
