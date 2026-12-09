const vi = {
  title: "Hỗ trợ trực tuyến",
  close: "Đóng cửa sổ chat",
  log: "Tin nhắn",
  inputLabel: "Nhập tin nhắn",
  placeholder: "Nhập tin nhắn…",
  send: "Gửi",
  sending: "Đang gửi…",
  sent: "Đã gửi",
  failed: "Gửi không được.",
  retry: "Gửi lại",
  you: "Bạn",
  staff: "Nhân viên",
  auto: "Tin tự động",
  bot: "Trợ lý tự động",
  reconnecting: "Đang kết nối lại…",
  rateLimited: (s: number) => `Bạn gửi hơi nhanh, thử lại sau ${s} giây.`,
  sessionError: "Không mở được phiên chat. Vui lòng tải lại trang.",
  privacy: "Quyền riêng tư",
  defaultGreeting: "Xin chào! Chúng tôi có thể giúp gì cho bạn?",
  askStaff: "Nhờ nhân viên hỗ trợ",
  askStaffDone: "Đã báo nhân viên. Nhân viên sẽ trả lời bạn sớm nhất có thể.",
  askStaffFailed: "Chưa báo được nhân viên, thử lại sau.",
};

export type WidgetStrings = typeof vi;
export type WidgetLocale = "vi" | "en" | "ja";

const en: WidgetStrings = {
  title: "Live support",
  close: "Close chat",
  log: "Messages",
  inputLabel: "Type a message",
  placeholder: "Type a message…",
  send: "Send",
  sending: "Sending…",
  sent: "Sent",
  failed: "Not sent.",
  retry: "Retry",
  you: "You",
  staff: "Agent",
  auto: "Automatic message",
  bot: "Automated assistant",
  reconnecting: "Reconnecting…",
  rateLimited: (s: number) => `You're sending too fast, try again in ${s}s.`,
  sessionError: "Could not start the chat. Please reload the page.",
  privacy: "Privacy",
  defaultGreeting: "Hello! How can we help you?",
  askStaff: "Talk to a person",
  askStaffDone: "We've let our team know. Someone will reply as soon as possible.",
  askStaffFailed: "Couldn't reach the team, please try again later.",
};

const SUPPORTED = new Set<string>(["vi", "en", "ja"]);

export function normalizeWidgetLocale(raw: string | null | undefined): WidgetLocale | null {
  if (!raw) return null;
  const sub = raw.trim().toLowerCase().replace("_", "-").split("-")[0];
  return SUPPORTED.has(sub) ? (sub as WidgetLocale) : null;
}

export function detectInitialLocale(
  search: string = typeof location !== "undefined" ? location.search : "",
  browserLang: string | undefined = typeof navigator !== "undefined" ? navigator.language : undefined,
): WidgetLocale {
  const fromUrl = normalizeWidgetLocale(new URLSearchParams(search).get("lang"));
  if (fromUrl) return fromUrl;
  const fromBrowser = normalizeWidgetLocale(browserLang);
  return fromBrowser ?? "vi";
}

export function syncStrings(locale: WidgetLocale): WidgetStrings {
  return locale === "en" ? en : vi;
}

export async function loadStrings(locale: WidgetLocale): Promise<WidgetStrings> {
  if (locale === "vi") return vi;
  if (locale === "en") return en;
  const mod = await import("./locales/ja");
  return mod.ja;
}

export const lang: WidgetLocale = detectInitialLocale();
export const t: WidgetStrings = syncStrings(lang);
