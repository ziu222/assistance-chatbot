import type { CustomerFieldKey, CustomerPatch, OrderPatchInput } from "./api";

const PHONE_VN = /^0\d{9}$/;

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
