/**
 * Unified Business Error Catalog: maps backend `ApiError` codes & HTTP statuses
 * into clear, actionable Vietnamese messages without leaking internal codes.
 */

import { ApiError } from "../api/client";

const CODE_MESSAGES: Record<string, string> = {
  invalid_credentials: "Email hoặc mật khẩu không đúng.",
  tenant_required: "Tài khoản thuộc nhiều cửa hàng, vui lòng nhập mã cửa hàng.",
  version_conflict: "Dữ liệu vừa được người khác cập nhật. Hệ thống đã tải bản mới nhất, bạn hãy thử lại.",
  agent_exists: "Kênh này đã có Trợ lý AI.",
  eval_gate_failed: "Cấu hình mới chưa vượt qua bài kiểm tra an toàn. Vui lòng kiểm tra lại kiến thức hoặc bản nháp.",
  budget_exhausted: "Cửa hàng đã chạm hạn mức chi phí AI trong ngày.",
  missing_required_fields: "Vui lòng điền đầy đủ các thông tin bắt buộc trước khi xác nhận.",
  order_already_closed: "Phiếu đặt hàng đã được xử lý hoặc hết hạn. Hệ thống sẽ tải trạng thái mới nhất.",
  use_external_redirect: "Đơn này thuộc luồng link sàn. Hãy dùng nút Chuyển hướng sàn.",
  catalog_item_stale_or_inactive: "Sản phẩm đồng bộ từ nguồn ngoài đã quá hạn hoặc ngừng bán. Hãy kiểm tra lại giá trước khi xác nhận.",
  invalid_payment_method: "Phương thức thanh toán không nằm trong cấu hình quy trình đơn.",
  missing_external_url: "Chưa có link sản phẩm/sàn hợp lệ để chuyển hướng đơn.",
  invalid_external_url: "Link chuyển hướng không hợp lệ (cần bắt đầu bằng http:// hoặc https://).",
  redirect_not_applicable: "Quy trình đơn hiện tại không dùng luồng chuyển hướng link ngoài.",
  source_managed_item: "Sản phẩm này được đồng bộ từ nguồn ngoài; vui lòng chỉnh sửa tại nguồn gốc.",
  missing_credentials: "Vui lòng nhập đầy đủ credentials kết nối sàn.",
  credentials_key_missing: "Máy chủ chưa cấu hình khóa mã hóa credentials.",
  auth_expired: "OAuth token của nguồn đã hết hạn; vui lòng kết nối lại.",
  disallowed_external_link: "Tin nhắn chứa link ngoài sàn không được phép trên kênh TMĐT này.",
  duplicate_reply_24h: "Nội dung trùng với tin đã gửi cho khách này trong 24 giờ gần đây (chống spam Shopee).",
  channel_capped_to_learning: "Kênh sàn đang bị giới hạn ở chế độ Learning để bảo vệ chính sách sàn.",
  provider_auth_expired: "OAuth token của kênh đã hết hạn; vui lòng kết nối lại.",
  forbidden: "Bạn không có quyền thực hiện thao tác này.",
};

export function formatBusinessError(
  error: unknown,
  options?: {
    overrides?: Partial<Record<string, string>>;
    fallback?: string;
  },
): string {
  const fallback = options?.fallback ?? "Không thực hiện được thao tác. Vui lòng thử lại sau.";
  if (!(error instanceof ApiError)) {
    return "Không kết nối được máy chủ. Vui lòng kiểm tra mạng và thử lại.";
  }

  if (options?.overrides?.[error.code]) {
    return options.overrides[error.code] as string;
  }

  if (error.code === "rate_limited") {
    return `Thao tác quá nhanh. Vui lòng đợi ${error.retryAfter ?? 60} giây rồi thử lại.`;
  }

  if (CODE_MESSAGES[error.code]) {
    return CODE_MESSAGES[error.code];
  }

  if (error.status === 403) return CODE_MESSAGES.forbidden;
  if (error.status === 404) return "Không tìm thấy dữ liệu yêu cầu.";
  if (error.status === 409) return CODE_MESSAGES.version_conflict;
  if (error.status === 422) return "Một số thông tin chưa hợp lệ. Vui lòng kiểm tra lại các ô đã nhập.";
  if (error.status >= 500) return "Hệ thống đang bận tạm thời. Vui lòng thử lại sau ít phút.";

  return fallback;
}
