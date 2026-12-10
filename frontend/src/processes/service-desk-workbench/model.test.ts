import { describe, expect, it } from "vitest";
import {
  AUTOMATION_STATUS_META,
  DIAGNOSTIC_REASON_TEXT,
  REPLY_WINDOW_META,
  formatIntentLabel,
  formatRunStatusLabel,
} from "./model";

describe("processes/service-desk-workbench/model", () => {
  it("provides formal Vietnamese copy for all status, reason, and reply window codes", () => {
    expect(Object.keys(AUTOMATION_STATUS_META)).toHaveLength(4);
    expect(Object.keys(DIAGNOSTIC_REASON_TEXT)).toHaveLength(11);
    expect(Object.keys(REPLY_WINDOW_META)).toHaveLength(4);
    expect(formatIntentLabel("price_quote")).toBe("Hỏi giá sản phẩm");
    expect(formatIntentLabel(null)).toBe("Chưa phân loại");
    expect(formatRunStatusLabel("drafted")).toBe("Đã tạo bản nháp");
  });
});
