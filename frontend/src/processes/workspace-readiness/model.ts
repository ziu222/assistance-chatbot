import type { BlockerCode, ChecklistItemId, OperationalState } from "./api";

export interface StateBadgeInfo {
  label: string;
  tone: "neutral" | "info" | "success" | "warn" | "danger";
}

export interface BlockerCopy {
  title: string;
  explanation: string;
  actionLabel: string;
}

export interface ChecklistCopy {
  title: string;
  description: string;
  actionLabel: string;
}

export const STATE_LABELS: Record<OperationalState, StateBadgeInfo> = {
  draft_setup: { label: "Đang thiết lập", tone: "neutral" },
  sandbox_shadow: { label: "Đang chạy nháp an toàn", tone: "info" },
  supervised_hybrid: { label: "AI hỗ trợ cùng nhân viên", tone: "success" },
  autopilot_active: { label: "AI tự động trả lời", tone: "success" },
  emergency_paused: { label: "AI đang tạm dừng", tone: "warn" },
};

export const BLOCKER_COPY: Record<BlockerCode, BlockerCopy> = {
  no_active_channel: {
    title: "Chưa có kênh chat đang hoạt động",
    explanation: "Hãy kết nối Webchat, Facebook Messenger hoặc Zalo OA để bắt đầu nhận tin nhắn khách hàng.",
    actionLabel: "Kết nối Kênh",
  },
  no_agent_configured: {
    title: "Chưa tạo Trợ lý AI cho cửa hàng",
    explanation: "Bấm Thiết lập nhanh 1 chạm để tự tạo Trợ lý AI ở chế độ chạy nháp an toàn ($5/ngày).",
    actionLabel: "Mở cài đặt Agent",
  },
  tenant_kill_switch_off: {
    title: "AI toàn cửa hàng đang tắt",
    explanation: "AI sẽ không phân tích hay viết nháp cho tin nhắn mới cho tới khi bạn bật lại.",
    actionLabel: "Bật AI cửa hàng",
  },
  daily_budget_exhausted: {
    title: "Đã chạm hạn mức chi phí AI hôm nay",
    explanation: "Hệ thống tự ngắt gọi AI để bảo vệ ngân sách. Nâng hạn mức ngày để tiếp tục.",
    actionLabel: "Điều chỉnh ngân sách",
  },
  agent_mode_manual: {
    title: "Trợ lý AI đang ở chế độ Thủ công",
    explanation: "Chuyển sang chế độ Chạy nháp (Shadow) để AI bắt đầu luyện tập từ hội thoại thật.",
    actionLabel: "Đổi chế độ Agent",
  },
  knowledge_empty: {
    title: "Kho kiến thức cửa hàng còn trống",
    explanation: "Thêm ít nhất 3 câu hỏi thường gặp hoặc danh mục sản phẩm để AI trả lời chính xác.",
    actionLabel: "Thêm Kiến thức",
  },
  agent_mode_shadow: {
    title: "Trợ lý AI đang chạy nháp nội bộ (chưa tự gửi cho khách)",
    explanation: "Đây là chế độ an toàn để bạn đọc thử bản nháp ở mục Chấm nháp trước khi bật tự động.",
    actionLabel: "Xem Chấm nháp",
  },
};

export const CHECKLIST_COPY: Record<ChecklistItemId, ChecklistCopy> = {
  channel: {
    title: "Kết nối kênh chat",
    description: "Webchat, Facebook Messenger hoặc Zalo OA đang hoạt động.",
    actionLabel: "Kênh",
  },
  knowledge: {
    title: "Nạp kiến thức cửa hàng (tối thiểu 3 mục)",
    description: "Câu hỏi thường gặp, chính sách đổi trả hoặc bảng giá sản phẩm.",
    actionLabel: "Kiến thức",
  },
  policy: {
    title: "Lưu kịch bản tin tự động & giờ mở cửa",
    description: "Lời chào đầu tiên và phản hồi ngoài giờ làm việc.",
    actionLabel: "Tin tự động",
  },
  agent: {
    title: "Bật Trợ lý AI cho cửa hàng",
    description: "Tạo Agent gắn kênh và bật ít nhất ở chế độ Chạy nháp.",
    actionLabel: "Agent",
  },
  budget: {
    title: "Ngân sách AI trong ngày ổn định",
    description: "Chưa chạm trần chi phí ngày của cửa hàng.",
    actionLabel: "Ngân sách",
  },
};
