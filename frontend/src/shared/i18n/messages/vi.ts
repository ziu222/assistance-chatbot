export const viMessages = {
  nav: {
    inbox: "Hộp thư",
    queue: "Cần xử lý",
    orders: "Đơn hàng",
    agent: "Agent",
    channels: "Kênh",
    policy: "Tin tự động",
    knowledge: "Kiến thức",
    learning: "Bot muốn học",
    shadow: "Chấm nháp",
    trace: "Trace",
  },
  topbar: {
    online: "Trực tuyến",
    reconnecting: "Đang kết nối lại…",
    logout: "Đăng xuất",
    uiLanguage: "Ngôn ngữ giao diện",
  },
  inbox: {
    localeAuto: "Tự động",
    localeOverrideLabel: "Ngôn ngữ hội thoại",
    localePinnedTitle: "Nhân viên đã ghim tay ngôn ngữ",
    localeDetectedTitle: "Tự nhận diện ngôn ngữ",
    statusOpen: "Đang mở",
    statusClosed: "Đã đóng",
    statusAll: "Tất cả",
    loadingConversations: "Đang tải hội thoại…",
    loadError: "Không tải được danh sách.",
    retry: "Thử lại",
    emptyAll: "Chưa có hội thoại nào. Tin từ widget sẽ hiện ở đây.",
    loadMore: "Tải thêm",
    loadingMore: "Đang tải…",
    flagHandoff: "Đánh dấu cần xử lý",
    returnToBot: "Trả lại cho bot",
    closeConversation: "Đóng hội thoại",
    closing: "Đang đóng…",
    reopenConversation: "Mở lại",
    reopening: "Đang mở…",
    deliveryPending: "Đang chuyển…",
    deliveryDelivered: "Đã giao",
    deliveryFailed: "Gửi thất bại",
  },
} as const;

export type TranslationSchema = {
  readonly [K in keyof typeof viMessages]: {
    readonly [P in keyof (typeof viMessages)[K]]: string;
  };
};
