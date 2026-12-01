import {
  ALL_ORDER_FIELDS,
  type ChannelOverride,
  type CustomerFieldKey,
  type CustomerPatch,
  type OrderFlowConfig,
  type OrderPatchInput,
  type OrderRequest,
} from "./api";

const PHONE_VN = /^0\d{9}$/;

/** Chỉ hiển thị phiếu đang thu thập hoặc đủ thông tin chờ xử lý trong khung chat. */
export function isOpenOrderStatus(status: OrderRequest["status"]): boolean {
  return status === "collecting" || status === "ready";
}

export function pickOpenOrderRequest(items: readonly OrderRequest[]): OrderRequest | null {
  return items.find((item) => isOpenOrderStatus(item.status)) ?? null;
}

export function orderRequestToEditValues(detail: OrderRequest): OrderEditFormValues {
  const firstItem = detail.items[0];
  return {
    quantity: firstItem?.quantity ? String(firstItem.quantity) : "",
    variant: firstItem?.variant ?? "",
    name: detail.customer.name ?? "",
    phone: detail.customer.phone ?? "",
    address: detail.customer.address ?? "",
    delivery_time: detail.customer.delivery_time ?? "",
    note: detail.customer.note ?? "",
  };
}

/** Chuẩn hóa SĐT Việt Nam (chấp nhận +84, 84, khoảng trắng, dấu chấm/gạch) về 0xxxxxxxxx. */
export function normalizeVnPhone(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const digits = trimmed.replace(/[\s.-]/g, "");
  const normalized = digits.startsWith("+84")
    ? "0" + digits.slice(3)
    : digits.startsWith("84") && digits.length === 11
      ? "0" + digits.slice(2)
      : digits;
  return PHONE_VN.test(normalized) ? normalized : null;
}

export type OrderEditFormValues = {
  quantity: string;
  variant: string;
  name: string;
  phone: string;
  address: string;
  delivery_time: string;
  note: string;
};

export type ValidationResult<T> = { ok: true; value: T } | { ok: false; error: string };

/** Validate dữ liệu form sửa phiếu đặt hàng; trường rỗng gửi `null` để xóa theo contract backend. */
export function validateOrderPatch(
  values: OrderEditFormValues,
  hasItems: boolean,
): ValidationResult<Omit<OrderPatchInput, "id">> {
  const customer: CustomerPatch = {};
  const textFields: CustomerFieldKey[] = ["name", "address", "delivery_time", "note"];
  for (const field of textFields) {
    const v = values[field].trim();
    customer[field] = v ? v : null;
  }

  const rawPhone = values.phone.trim();
  if (!rawPhone) {
    customer.phone = null;
  } else {
    const phone = normalizeVnPhone(rawPhone);
    if (!phone) {
      return { ok: false, error: "Số điện thoại chưa hợp lệ (cần 10 số bắt đầu bằng 0 hoặc +84)." };
    }
    customer.phone = phone;
  }

  const payload: Omit<OrderPatchInput, "id"> = { customer };
  if (hasItems) {
    const qtyRaw = values.quantity.trim();
    if (qtyRaw) {
      const qty = Number(qtyRaw);
      if (!Number.isInteger(qty) || qty < 1 || qty > 999) {
        return { ok: false, error: "Số lượng phải là số nguyên từ 1 đến 999." };
      }
      payload.quantity = qty;
    }
    const variant = values.variant.trim();
    payload.variant = variant ? variant : null;
  }

  return { ok: true, value: payload };
}

/** Validate và chuẩn hóa OrderFlowConfig trước khi phát hành release mới. */
export function validateOrderFlowConfig(cfg: OrderFlowConfig): ValidationResult<OrderFlowConfig> {
  const confirmText = cfg.confirm_text.trim();
  if (!confirmText) {
    return { ok: false, error: "Câu xác nhận sau khi đủ thông tin không được để trống." };
  }
  if (confirmText.length > 500) {
    return { ok: false, error: "Câu xác nhận tối đa 500 ký tự." };
  }

  const paymentText = cfg.payment_text?.trim() || null;
  if (paymentText && paymentText.length > 1000) {
    return { ok: false, error: "Hướng dẫn thanh toán tối đa 1000 ký tự." };
  }

  const checkoutUrl = cfg.checkout_url?.trim() || null;
  if (checkoutUrl && !checkoutUrl.startsWith("https://")) {
    return { ok: false, error: "Link thanh toán website phải bắt đầu bằng https://." };
  }
  if (cfg.destination === "website_checkout" && !checkoutUrl) {
    return { ok: false, error: "Chọn gửi link thanh toán website thì cần nhập link https://." };
  }

  const orderedRequired = ALL_ORDER_FIELDS.filter((f) => cfg.required_fields.includes(f));
  const cleanedByChannel: Record<string, ChannelOverride> = {};
  for (const [provider, ov] of Object.entries(cfg.by_channel ?? {})) {
    const dest = ov.destination ?? null;
    const req = ov.required_fields ? ALL_ORDER_FIELDS.filter((f) => ov.required_fields!.includes(f)) : null;
    if (dest || (req && req.length > 0)) {
      cleanedByChannel[provider] = {
        destination: dest,
        required_fields: req && req.length > 0 ? req : null,
      };
    }
  }

  return {
    ok: true,
    value: {
      ...cfg,
      required_fields: orderedRequired,
      payment_text: paymentText,
      confirm_text: confirmText,
      checkout_url: checkoutUrl,
      by_channel: cleanedByChannel,
    },
  };
}
