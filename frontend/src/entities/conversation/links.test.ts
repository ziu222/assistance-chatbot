import { describe, expect, it } from "vitest";
import type { Conversation } from "./list";
import { linkableCustomers } from "./links";

function makeConv(id: string, customerId: string, name: string, provider: "webchat" | "messenger" | "zalo_oa"): Conversation {
  return {
    id,
    status: "open",
    last_sequence: 1,
    last_message_at: "2026-12-04T00:00:00Z",
    last_message_preview: "Xin chào",
    unread_count: 0,
    version: 1,
    handling: "bot",
    created_at: "2026-12-04T00:00:00Z",
    closed_at: null,
    customer: { id: customerId, display_name: name },
    connection: { id: `conn-${provider}`, provider },
    capabilities: null,
    reply_window_expires_at: null,
  };
}

describe("linkableCustomers", () => {
  it("excludes self, already linked customers, and deduplicates multiple conversations", () => {
    const convs = [
      makeConv("c1", "cust-self", "Tôi", "webchat"),
      makeConv("c2", "cust-linked", "Đã nối", "zalo_oa"),
      makeConv("c3", "cust-other", "Khách B", "messenger"),
      makeConv("c4", "cust-other", "Khách B", "webchat"),
      makeConv("c5", "cust-third", "Khách C", "zalo_oa"),
    ];
    expect(linkableCustomers(convs, "cust-self", ["cust-linked"])).toEqual([
      { customerId: "cust-other", displayName: "Khách B", provider: "messenger" },
      { customerId: "cust-third", displayName: "Khách C", provider: "zalo_oa" },
    ]);
  });
});
