import { ApiError } from "../../shared/api/client";
import type { CreateMessengerInput, CreateZaloInput } from "./api";

export const MAX_PAGE_ID_LENGTH = 128;
export const MIN_SECRET_LENGTH = 8;
export const MAX_SECRET_LENGTH = 1024;

const PAGE_ID_RE = /^[A-Za-z0-9._-]+$/;
const CONTROL_CHAR_RE = /[\u0000-\u001F\u007F-\u009F]/;

export type SecretField = "page_access_token" | "app_secret" | "verify_token";
export type MessengerField = "page_id" | SecretField;

export type ZaloSecretField = "oa_secret_key" | "access_token" | "refresh_token";
export type ZaloField = "oa_id" | "app_id" | ZaloSecretField;

export type RotateMessengerInput = {
  page_access_token?: string;
  app_secret?: string;
  verify_token?: string;
};

export type RotateZaloInput = {
  app_id?: string;
  oa_secret_key?: string;
  access_token?: string;
  refresh_token?: string;
};

export type ValidationResult<T, F extends string = MessengerField> =
  | { ok: true; data: T }
  | { ok: false; message: string; fields: Partial<Record<F, string>> };

const SECRET_FIELDS: readonly { key: SecretField; label: string }[] = [
  { key: "page_access_token", label: "Page Access Token" },
  { key: "app_secret", label: "App Secret" },
  { key: "verify_token", label: "Verify Token" },
];

const ZALO_SECRET_FIELDS: readonly { key: ZaloSecretField; label: string }[] = [
  { key: "oa_secret_key", label: "OA Secret Key" },
  { key: "access_token", label: "Access Token" },
  { key: "refresh_token", label: "Refresh Token" },
];

function validateAccountId(raw: string, label: string): string | null {
  const value = raw.trim();
  if (!value) return `Nhập ${label}.`;
  if (value.length > MAX_PAGE_ID_LENGTH) return `${label} tối đa ${MAX_PAGE_ID_LENGTH} ký tự.`;
  if (!PAGE_ID_RE.test(value))
    return `${label} chỉ gồm chữ, số và ký tự . _ - (không khoảng trắng).`;
  return null;
}

function validatePageId(raw: string): string | null {
  return validateAccountId(raw, "Page ID Facebook");
}

function validateSecret(raw: string, label: string): string | null {
  const value = raw.trim();
  if (!value) return `Nhập ${label}.`;
  if (CONTROL_CHAR_RE.test(value)) return `${label} chứa ký tự điều khiển không hợp lệ.`;
  if (value.length < MIN_SECRET_LENGTH) return `${label} phải có ít nhất ${MIN_SECRET_LENGTH} ký tự.`;
  if (value.length > MAX_SECRET_LENGTH) return `${label} tối đa ${MAX_SECRET_LENGTH} ký tự.`;
  return null;
}

/** Kiểm tra form kết nối Facebook Messenger mới trước khi gửi lên server. */
export function validateMessengerCreate(input: CreateMessengerInput): ValidationResult<CreateMessengerInput> {
  const fields: Partial<Record<MessengerField, string>> = {};
  const pageIdErr = validatePageId(input.page_id);
  if (pageIdErr) fields.page_id = pageIdErr;

  for (const { key, label } of SECRET_FIELDS) {
    const err = validateSecret(input[key], label);
    if (err) fields[key] = err;
  }

  const first = Object.values(fields)[0];
  if (first) return { ok: false, message: first, fields };

  return {
    ok: true,
    data: {
      page_id: input.page_id.trim(),
      page_access_token: input.page_access_token.trim(),
      app_secret: input.app_secret.trim(),
      verify_token: input.verify_token.trim(),
    },
  };
}

/** Kiểm tra form xoay vòng token/secret: ít nhất 1 trường được nhập và đạt độ dài tối thiểu. */
export function validateMessengerRotate(input: RotateMessengerInput): ValidationResult<RotateMessengerInput> {
  const fields: Partial<Record<MessengerField, string>> = {};
  const data: RotateMessengerInput = {};

  for (const { key, label } of SECRET_FIELDS) {
    const raw = input[key];
    if (raw === undefined || raw === "") continue;
    const err = validateSecret(raw, label);
    if (err) fields[key] = err;
    else data[key] = raw.trim();
  }

  const first = Object.values(fields)[0];
  if (first) return { ok: false, message: first, fields };

  if (Object.keys(data).length === 0) {
    return {
      ok: false,
      message: "Nhập ít nhất một trường token hoặc secret mới để cập nhật.",
      fields: {},
    };
  }

  return { ok: true, data };
}

/** Kiểm tra form kết nối Zalo OA mới trước khi gửi lên server. */
export function validateZaloCreate(input: CreateZaloInput): ValidationResult<CreateZaloInput, ZaloField> {
  const fields: Partial<Record<ZaloField, string>> = {};
  const oaIdErr = validateAccountId(input.oa_id, "OA ID");
  if (oaIdErr) fields.oa_id = oaIdErr;
  const appIdErr = validateAccountId(input.app_id, "App ID");
  if (appIdErr) fields.app_id = appIdErr;

  for (const { key, label } of ZALO_SECRET_FIELDS) {
    const err = validateSecret(input[key], label);
    if (err) fields[key] = err;
  }

  const first = Object.values(fields)[0];
  if (first) return { ok: false, message: first, fields };

  return {
    ok: true,
    data: {
      oa_id: input.oa_id.trim(),
      app_id: input.app_id.trim(),
      oa_secret_key: input.oa_secret_key.trim(),
      access_token: input.access_token.trim(),
      refresh_token: input.refresh_token.trim(),
    },
  };
}

/** Kiểm tra form xoay vòng credentials Zalo OA: ít nhất 1 trường được nhập hợp lệ. */
export function validateZaloRotate(input: RotateZaloInput): ValidationResult<RotateZaloInput, ZaloField> {
  const fields: Partial<Record<ZaloField, string>> = {};
  const data: RotateZaloInput = {};

  if (input.app_id !== undefined && input.app_id !== "") {
    const err = validateAccountId(input.app_id, "App ID");
    if (err) fields.app_id = err;
    else data.app_id = input.app_id.trim();
  }
  for (const { key, label } of ZALO_SECRET_FIELDS) {
    const raw = input[key];
    if (raw === undefined || raw === "") continue;
    const err = validateSecret(raw, label);
    if (err) fields[key] = err;
    else data[key] = raw.trim();
  }

  const first = Object.values(fields)[0];
  if (first) return { ok: false, message: first, fields };

  if (Object.keys(data).length === 0) {
    return {
      ok: false,
      message: "Nhập ít nhất một trường thông tin Zalo OA mới để cập nhật.",
      fields: {},
    };
  }

  return { ok: true, data };
}

const CHANNEL_API_ERRORS: Record<string, string> = {
  channel_exists: "Tài khoản kênh này đã được kết nối và đang hoạt động.",
  credentials_key_missing:
    "Máy chủ chưa cấu hình khóa mã hóa kênh (CHANNEL_CREDENTIALS_KEY). Liên hệ kỹ thuật để thiết lập.",
  invalid_request: "Thông tin kết nối chưa hợp lệ. Kiểm tra lại ID kênh và các token/secret (tối thiểu 8 ký tự).",
  not_found: "Không tìm thấy kết nối kênh này.",
  forbidden: "Chỉ chủ shop hoặc quản trị viên mới quản lý được kết nối kênh.",
};

/** Map mã lỗi API `/api/v1/channels` sang thông báo tiếng Việt dễ hiểu. */
export function channelApiErrorMessage(code: string): string {
  return CHANNEL_API_ERRORS[code] ?? "Không thực hiện được thao tác với kênh. Vui lòng thử lại.";
}

/** Chuyển lỗi từ TanStack Query mutation thành câu thông báo tiếng Việt an toàn. */
export function formatChannelError(error: unknown): string {
  if (error instanceof ApiError) return channelApiErrorMessage(error.code);
  return "Không kết nối được máy chủ. Vui lòng thử lại.";
}

const ORIGIN_RE = /^https?:\/\/[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:\d{1,5})?$/;
const WILDCARD_ORIGIN_RE =
  /^https:\/\/\*\.[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+(:\d{1,5})?$/;

/** Kiểm tra một origin đã chuẩn hóa có phải wildcard một cấp (`https://*.domain.tld`) hay không. */
export function isWildcardOrigin(origin: string): boolean {
  return WILDCARD_ORIGIN_RE.test(origin.trim().toLowerCase().replace(/\/+$/, ""));
}

/** Tách và kiểm tra danh sách origin được phép nhúng widget (mỗi dòng hoặc dấu phẩy một origin). */
export function parseOriginsInput(
  raw: string,
  options?: { allowWildcard?: boolean },
): { ok: true; origins: string[]; hasWildcard: boolean } | { ok: false; message: string } {
  const allowWildcard = Boolean(options?.allowWildcard);
  const parts = raw
    .split(/[\n,]/)
    .map((s) => s.trim().toLowerCase().replace(/\/+$/, ""))
    .filter(Boolean);
  if (parts.length === 0) {
    return { ok: false, message: "Nhập ít nhất một tên miền được phép nhúng (vd: https://shop.vn)." };
  }
  if (parts.length > 10) {
    return { ok: false, message: "Tối đa 10 tên miền cho mỗi widget." };
  }
  const unique: string[] = [];
  let hasWildcard = false;
  for (const p of parts) {
    const isWildcard = WILDCARD_ORIGIN_RE.test(p);
    if (isWildcard) {
      if (!allowWildcard) {
        return {
          ok: false,
          message: `Tên miền wildcard "${p}" cần tích chọn xác nhận cho phép wildcard subdomain trước khi lưu.`,
        };
      }
      hasWildcard = true;
    } else if (!ORIGIN_RE.test(p)) {
      return {
        ok: false,
        message: `Tên miền "${p}" chưa đúng dạng scheme://host[:port] (hoặc wildcard một cấp https://*.domain.vn, không chứa đường dẫn).`,
      };
    }
    if (!unique.includes(p)) unique.push(p);
  }
  return { ok: true, origins: unique, hasWildcard };
}

/** Định dạng trạng thái tín hiệu nhúng thụ động hiển thị trên trang Kênh bán hàng. */
export function formatEmbedHealth(
  lastSeenOrigin?: string | null,
  lastSeenAt?: string | null,
): { seen: boolean; text: string } {
  if (!lastSeenOrigin || !lastSeenAt) {
    return { seen: false, text: "Chưa thấy trang nào nhúng" };
  }
  const parsed = new Date(lastSeenAt);
  const when = Number.isNaN(parsed.getTime()) ? lastSeenAt : parsed.toLocaleString("vi-VN");
  return { seen: true, text: `Đã nhận tín hiệu từ ${lastSeenOrigin} lúc ${when}` };
}

/** Dựng đoạn mã nhúng `<script>` an toàn cho widget webchat. */
export function buildEmbedSnippet(publicOrigin: string, publicKey: string): string {
  const origin = publicOrigin.trim().replace(/\/+$/, "") || window.location.origin;
  return `<script src="${origin}/widget/loader.js" data-key="${publicKey}" async></script>`;
}

/** Dựng URL trang chat độc lập `/c/{public_key}` (dùng cho link bio, mã QR, email). */
export function buildStandaloneChatUrl(publicOrigin: string, publicKey: string): string {
  const origin = publicOrigin.trim().replace(/\/+$/, "") || window.location.origin;
  return `${origin}/c/${publicKey}`;
}
