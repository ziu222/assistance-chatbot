import type {
  AutomationStatusCode,
  BottleneckCode,
  ConversationReasonCode,
  ReplyWindowStatus,
} from "./api";

export interface StatusPresentation {
  label: string;
  tone: "success" | "info" | "warn" | "neutral";
}

export const AUTOMATION_STATUS_META: Record<AutomationStatusCode, StatusPresentation> = {
  active_autopilot: { label: "Tự động phản hồi đang bật", tone: "success" },
  active_learning: { label: "Hỗ trợ soạn nháp cho nhân viên", tone: "info" },
  active_shadow: { label: "Đang chạy nháp nội bộ", tone: "info" },
  paused: { label: "Tạm dừng tự động hóa", tone: "warn" },
};

export const DIAGNOSTIC_REASON_TEXT: Record<ConversationReasonCode, string> = {
  conversation_closed: "Hội thoại đã được đóng nên hệ thống ngừng xử lý tự động.",
  staff_handling: "Nhân viên đang trực tiếp tiếp nhận và phản hồi hội thoại này.",
  waiting_human_handoff: "Hội thoại đang chờ nhân viên tiếp nhận theo yêu cầu chuyển giao.",
  tenant_ai_disabled: "Tính năng Trợ lý AI của toàn cửa hàng hiện đang được tắt.",
  daily_budget_exhausted: "Cửa hàng đã sử dụng hết hạn mức ngân sách AI trong ngày.",
  no_agent_on_channel: "Kênh kết nối này chưa được gán Trợ lý AI phụ trách.",
  agent_mode_manual: "Trợ lý AI của kênh đang thiết lập ở chế độ Thủ công.",
  provider_auth_expired: "OAuth token của kênh đã hết hạn; cần kết nối lại trước khi phản hồi.",
  reply_window_expired: "Đã quá khung thời gian phản hồi cho phép của kênh nhắn tin.",
  marketplace_link_restricted: "Bản nháp chứa link ngoài danh sách domain sàn cho phép; giữ ở Learning để nhân viên rà soát.",
  duplicate_reply_24h: "Bản nháp trùng nội dung đã gửi cho khách này trong 24 giờ qua (chặn theo quy tắc Shopee).",
  channel_capped_to_learning: "Kênh sàn TMĐT được giới hạn ở chế độ Learning để bảo vệ chính sách sàn; nhân viên duyệt nháp 1 chạm.",
  shadow_draft_only: "Trợ lý AI tạo bản nháp nội bộ để kiểm định chất lượng, chưa gửi tới khách hàng.",
  learning_assisted: "Trợ lý AI chuẩn bị sẵn câu trả lời gợi ý để nhân viên duyệt trước khi gửi.",
  autopilot_enabled: "Trợ lý AI tự động phản hồi cho các nhóm yêu cầu đã đạt chuẩn kiểm định.",
};

export const BOTTLENECK_META: Record<BottleneckCode, StatusPresentation> = {
  none: { label: "Không vướng giới hạn", tone: "neutral" },
  ai: { label: "Nút thắt: Cấu hình AI", tone: "warn" },
  budget: { label: "Nút thắt: Ngân sách FinOps", tone: "warn" },
  channel_policy: { label: "Nút thắt: Chính sách kênh / sàn", tone: "info" },
};

export const REPLY_WINDOW_META: Record<ReplyWindowStatus, StatusPresentation> = {
  unlimited: { label: "Không giới hạn thời gian", tone: "neutral" },
  open: { label: "Còn hiệu lực phản hồi", tone: "success" },
  expiring_soon: { label: "Sắp hết hạn phản hồi (< 2 giờ)", tone: "warn" },
  expired: { label: "Đã quá khung thời gian phản hồi", tone: "warn" },
};

const INTENT_LABELS: Record<string, string> = {
  greeting: "Chào hỏi",
  price_quote: "Hỏi giá sản phẩm",
  faq: "Câu hỏi thường gặp",
  order_create: "Đặt hàng",
  order_status: "Tra cứu đơn hàng",
  complaint: "Khiếu nại",
  handoff: "Yêu cầu gặp nhân viên",
  other: "Yêu cầu khác",
};

const RUN_STATUS_LABELS: Record<string, string> = {
  drafted: "Đã tạo bản nháp",
  sent: "Đã gửi tự động",
  skipped: "Đã bỏ qua theo quy tắc",
  failed: "Gặp lỗi xử lý",
  running: "Đang xử lý",
};

export function formatIntentLabel(intent: string | null): string {
  if (!intent) return "Chưa phân loại";
  return INTENT_LABELS[intent] ?? intent;
}

export function formatRunStatusLabel(status: string): string {
  return RUN_STATUS_LABELS[status] ?? status;
}
