import { describe, expect, it, vi } from "vitest";
import {
  buildFrameUrl,
  createEventBus,
  parseLoaderOptions,
  replayQueue,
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
      }),
    ).toEqual({
      label: "Hỗ trợ ngay",
      position: "left",
      offset: 36,
      open: true,
      lang: "en",
      mode: "inline",
    });

    expect(parseLoaderOptions({ offset: "-50" }).offset).toBe(0);
    expect(parseLoaderOptions({ offset: "999" }).offset).toBe(200);
    expect(parseLoaderOptions({ offset: "abc", lang: "fr", position: "top" })).toMatchObject({
      offset: 20,
      lang: null,
      position: "right",
    });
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
      on: (event, fn) => {
        calls.push(`on:${event}`);
        fn();
        return () => {};
      },
    };

    replayQueue(api, [
      ["on", "open", cb],
      ["open"],
      ["toggle"],
      ["close"],
      ["unknown_method"],
      null,
      [],
    ]);

    expect(calls).toEqual(["on:open", "open", "toggle", "close"]);
    expect(cb).toHaveBeenCalledTimes(1);
  });
});
