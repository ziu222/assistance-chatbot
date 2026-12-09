const LOCALE_TAGS: Record<string, string> = {
  vi: "vi-VN",
  en: "en-US",
  ja: "ja-JP",
};

const formatters = new Map<string, { time: Intl.DateTimeFormat; day: Intl.DateTimeFormat }>();

function getFormatters(locale?: string) {
  const tag = (locale && LOCALE_TAGS[locale.toLowerCase().split("-")[0]]) || "vi-VN";
  let entry = formatters.get(tag);
  if (!entry) {
    entry = {
      time: new Intl.DateTimeFormat(tag, { hour: "2-digit", minute: "2-digit" }),
      day: new Intl.DateTimeFormat(tag, { day: "2-digit", month: "2-digit" }),
    };
    formatters.set(tag, entry);
  }
  return entry;
}

/** Hôm nay: giờ:phút; ngày khác: ngày/tháng. */
export function formatTime(iso: string | null, now = new Date(), locale?: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  const fmt = getFormatters(locale);
  return d.toDateString() === now.toDateString() ? fmt.time.format(d) : fmt.day.format(d);
}
