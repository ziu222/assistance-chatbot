import { describe, expect, it, vi } from "vitest";
import {
  buildFrameUrl,
  createEventBus,
  parseLoaderOptions,
  replayQueue,
  resolveInlineContainer,
  type AtlasChatApi,
} from "./options";

describe("widget loader options", () => {
  it("uses sensible defaults when optional data-* attributes are omitted", () => {
    expect(parseLoaderOptions({})).toEqual({
      label: "Chat",
      position: "right",
      offset: 20,
      open: false,
      lang: null,
      mode: "floating",
      target: null,
      height: "600px",
    });
  });

  it("parses valid options and clamps offset safely", () => {
    expect(
      parseLoaderOptions({
        label: "  Hỗ trợ ngay  ",
        position: "left",
        offset: "36",
        open: "true",
        lang: "en",
        mode: "inline",
        target: "  #atlas-chat  ",
        height: "520px",
      }),
    ).toEqual({
      label: "Hỗ trợ ngay",
      position: "left",
      offset: 36,
      open: true,
      lang: "en",
      mode: "inline",
      target: "#atlas-chat",
      height: "520px",
    });

    expect(parseLoaderOptions({ offset: "-50" }).offset).toBe(0);
    expect(parseLoaderOptions({ offset: "999" }).offset).toBe(200);
    expect(parseLoaderOptions({ offset: "abc", lang: "fr", position: "top" })).toMatchObject({
      offset: 20,
      lang: null,
      position: "right",
    });
    expect(parseLoaderOptions({ lang: "auto" }).lang).toBeNull();
    expect(parseLoaderOptions({ lang: "ja-JP" }).lang).toBe("ja");
    expect(parseLoaderOptions({ height: "80vh" }).height).toBe("80vh");
    expect(parseLoaderOptions({ height: "100%" }).height).toBe("100%");
    // Chặn chèn CSS qua data-height
    expect(parseLoaderOptions({ height: "500px; background: red" }).height).toBe("600px");
    expect(parseLoaderOptions({ height: "calc(100vh)" }).height).toBe("600px");
  });

  it("resolves inline container safely without throwing on invalid selectors", () => {
    const fakeEl = {} as Element;
    const okDoc = { querySelector: vi.fn().mockReturnValue(fakeEl) };
    expect(resolveInlineContainer("#atlas-chat", okDoc)).toBe(fakeEl);
    expect(resolveInlineContainer(null, okDoc)).toBeNull();

    const badDoc = {
      querySelector: vi.fn().mockImplementation(() => {
        throw new Error("SyntaxError: invalid selector");
      }),
    };
    expect(resolveInlineContainer("###invalid", badDoc)).toBeNull();
  });

  it("builds encoded iframe URL with optional lang query", () => {
    expect(buildFrameUrl("https://api.shop.vn", "wpk_123", null)).toBe(
      "https://api.shop.vn/w/wpk_123",
    );
    expect(buildFrameUrl("https://api.shop.vn", "wpk_123", "en")).toBe(
      "https://api.shop.vn/w/wpk_123?lang=en",
    );
  });
});

describe("widget loader event bus and early queue", () => {
  it("subscribes, emits, unsubscribes, and isolates throwing listeners", () => {
    const bus = createEventBus();
    const seen: string[] = [];
    const offOpen = bus.on("open", () => seen.push("open-1"));
    bus.on("open", () => {
      throw new Error("host bug");
    });
    bus.on("open", () => seen.push("open-2"));
    bus.on("unread", () => seen.push("unread"));

    bus.emit("open");
    bus.emit("unread");
    offOpen();
    bus.emit("open");

    expect(seen).toEqual(["open-1", "open-2", "unread", "open-2"]);
  });

  it("replays AtlasChat.q commands in order and ignores invalid entries", () => {
    const calls: string[] = [];
    const cb = vi.fn();
    const api: AtlasChatApi = {
      open: () => calls.push("open"),
      close: () => calls.push("close"),
      toggle: () => calls.push("toggle"),
      setLocale: (code) => calls.push(`setLocale:${code}`),
      on: (event, fn) => {
        calls.push(`on:${event}`);
        fn();
        return () => {};
      },
    };

    replayQueue(api, [
      ["on", "open", cb],
      ["setLocale", "ja"],
      ["open"],
      ["toggle"],
      ["close"],
      ["unknown_method"],
      null,
      [],
    ]);

    expect(calls).toEqual(["on:open", "setLocale:ja", "open", "toggle", "close"]);
    expect(cb).toHaveBeenCalledTimes(1);
  });
});
