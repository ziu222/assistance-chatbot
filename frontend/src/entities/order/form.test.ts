import { describe, expect, it } from "vitest";
import type { OrderFlowConfig, OrderRequest } from "./api";
import {
  normalizeVnPhone,
  orderRequestToEditValues,
  pickOpenOrderRequest,
  validateOrderFlowConfig,
  validateOrderPatch,
} from "./form";

describe("order request form validation", () => {
  it("normalizes Vietnamese phone numbers", () => {
    expect(normalizeVnPhone("0912 345 678")).toBe("0912345678");
    expect(normalizeVnPhone("+84 912-345.678")).toBe("0912345678");
    expect(normalizeVnPhone("84912345678")).toBe("0912345678");
    expect(normalizeVnPhone("12345")).toBeNull();
    expect(normalizeVnPhone("   ")).toBeNull();
  });

  it("validates order patch and converts empty fields to null", () => {
    const ok = validateOrderPatch(
      {
        quantity: "2",
        variant: "Size L",
        name: "Nguyễn Văn A",
        phone: "+84 987 654 321",
        address: "123 Lê Lợi, Q1",
        delivery_time: "  ",
        note: "Giao giờ hành chính",
      },
      true,
    );
    expect(ok).toEqual({
      ok: true,
      value: {
        quantity: 2,
        variant: "Size L",
        customer: {
          name: "Nguyễn Văn A",
          phone: "0987654321",
          address: "123 Lê Lợi, Q1",
          delivery_time: null,
          note: "Giao giờ hành chính",
        },
      },
    });
  });

  it("rejects invalid phone or quantity", () => {
    const badPhone = validateOrderPatch(
      { quantity: "1", variant: "", name: "", phone: "09123", address: "", delivery_time: "", note: "" },
      true,
    );
    expect(badPhone.ok).toBe(false);

    const badQty = validateOrderPatch(
      { quantity: "0", variant: "", name: "", phone: "", address: "", delivery_time: "", note: "" },
      true,
    );
    expect(badQty.ok).toBe(false);
  });
});

describe("order flow config validation", () => {
  const base: OrderFlowConfig = {
    enabled: true,
    required_fields: ["phone", "product"],
    payment_methods: ["cod"],
    payment_text: "  Chuyển khoản MB 123456  ",
    destination: "staff_confirms",
    confirm_text: "  Dạ em ghi nhận ạ.  ",
    by_channel: {
      webchat: { destination: "product_link", required_fields: null },
      messenger: { destination: null, required_fields: null },
    },
    checkout_url: "",
  };

  it("normalizes order of required_fields and strips empty channel overrides", () => {
    const res = validateOrderFlowConfig(base);
    expect(res.ok).toBe(true);
    if (res.ok) {
      expect(res.value.required_fields).toEqual(["product", "phone"]);
      expect(res.value.confirm_text).toBe("Dạ em ghi nhận ạ.");
      expect(res.value.payment_text).toBe("Chuyển khoản MB 123456");
      expect(res.value.checkout_url).toBeNull();
      expect(Object.keys(res.value.by_channel)).toEqual(["webchat"]);
    }
  });

  it("requires https checkout_url when destination is website_checkout", () => {
    const bad = validateOrderFlowConfig({ ...base, destination: "website_checkout", checkout_url: "http://shop.vn/pay" });
    expect(bad.ok).toBe(false);
    const missing = validateOrderFlowConfig({ ...base, destination: "website_checkout", checkout_url: "" });
    expect(missing.ok).toBe(false);
    const ok = validateOrderFlowConfig({ ...base, destination: "website_checkout", checkout_url: "https://shop.vn/pay" });
    expect(ok.ok).toBe(true);
  });
});

describe("conversation order helpers", () => {
  const sample = (status: OrderRequest["status"]): OrderRequest => ({
    id: `req-${status}`,
    conversation_id: "conv-1",
    status,
    channel: "webchat",
    destination: "staff_confirms",
    customer_name: "Lan",
    items: [{ sku: "AK-02", name: "Áo khoác gió", variant: "M đen", quantity: 2, unit_price_vnd: 350000 }],
    subtotal_vnd: 700000,
    customer: { name: "Lan", phone: "0912345678" },
    unverified: ["name"],
    missing: ["address"],
    opened_at: "2026-12-01T08:00:00Z",
  });

  it("picks only collecting or ready order requests", () => {
    expect(pickOpenOrderRequest([])).toBeNull();
    expect(pickOpenOrderRequest([sample("confirmed"), sample("cancelled"), sample("expired")])).toBeNull();
    expect(pickOpenOrderRequest([sample("confirmed"), sample("collecting")])?.id).toBe("req-collecting");
    expect(pickOpenOrderRequest([sample("ready"), sample("collecting")])?.id).toBe("req-ready");
  });

  it("maps order request detail into edit form values", () => {
    expect(orderRequestToEditValues(sample("ready"))).toEqual({
      quantity: "2",
      variant: "M đen",
      name: "Lan",
      phone: "0912345678",
      address: "",
      delivery_time: "",
      note: "",
    });
  });
});
