// Hàm thuần cho loader: phân tích thuộc tính data-*, hàng đợi gọi sớm và event bus không chứa PII.

export type LoaderPosition = "left" | "right";
export type LoaderLang = "vi" | "en" | "ja";
export type LoaderMode = "floating" | "inline";
export type AtlasChatEvent = "open" | "close" | "unread";

export type LoaderOptions = {
  label: string;
  position: LoaderPosition;
  offset: number;
  open: boolean;
  lang: LoaderLang | null;
  mode: LoaderMode;
  target: string | null;
  height: string;
};

export type AtlasChatApi = {
  open: () => void;
  close: () => void;
  toggle: () => void;
  setLocale: (code: string) => void;
  on: (event: AtlasChatEvent, listener: () => void) => () => void;
};

const VALID_EVENTS = new Set<AtlasChatEvent>(["open", "close", "unread"]);
const VALID_LANGS = new Set<string>(["vi", "en", "ja"]);
const SAFE_HEIGHT_RE = /^\d{2,4}(px|vh|%)$/;

export function parseLoaderLang(raw: string | undefined): LoaderLang | null {
  if (!raw) return null;
  const sub = raw.trim().toLowerCase().replace("_", "-").split("-")[0];
  if (sub === "auto") return null;
  return VALID_LANGS.has(sub) ? (sub as LoaderLang) : null;
}

export function parseLoaderOptions(dataset: Record<string, string | undefined>): LoaderOptions {
  const label = (dataset.label || "").trim() || "Chat";
  const position: LoaderPosition = dataset.position === "left" ? "left" : "right";
  const rawOffset = Number(dataset.offset);
  const offset =
    dataset.offset !== undefined && Number.isFinite(rawOffset)
      ? Math.max(0, Math.min(200, Math.round(rawOffset)))
      : 20;
  const open = dataset.open === "true";
  const lang = parseLoaderLang(dataset.lang);
  const mode: LoaderMode = dataset.mode === "inline" ? "inline" : "floating";
  const target = (dataset.target || "").trim() || null;
  const rawHeight = (dataset.height || "").trim().toLowerCase();
  const height = SAFE_HEIGHT_RE.test(rawHeight) ? rawHeight : "600px";
  return { label, position, offset, open, lang, mode, target, height };
}

export function resolveInlineContainer(
  selector: string | null,
  doc: Pick<Document, "querySelector">,
): Element | null {
  if (!selector) return null;
  try {
    return doc.querySelector(selector);
  } catch {
    return null;
  }
}

export function buildFrameUrl(origin: string, key: string, lang: LoaderLang | null): string {
  const base = `${origin}/w/${encodeURIComponent(key)}`;
  return lang ? `${base}?lang=${lang}` : base;
}

export function createEventBus() {
  const listeners: Record<AtlasChatEvent, Set<() => void>> = {
    open: new Set(),
    close: new Set(),
    unread: new Set(),
  };

  const on = (event: AtlasChatEvent, fn: () => void): (() => void) => {
    if (!VALID_EVENTS.has(event) || typeof fn !== "function") return () => {};
    listeners[event].add(fn);
    return () => {
      listeners[event].delete(fn);
    };
  };

  const emit = (event: AtlasChatEvent): void => {
    if (!VALID_EVENTS.has(event)) return;
    for (const fn of [...listeners[event]]) {
      try {
        fn();
      } catch {
        // Lỗi ở callback trang chủ không được làm hỏng widget.
      }
    }
  };

  return { on, emit };
}

export function replayQueue(api: AtlasChatApi, queue: unknown): void {
  if (!Array.isArray(queue)) return;
  for (const item of queue) {
    if (!Array.isArray(item) || item.length === 0) continue;
    const [method, ...args] = item;
    if (method === "open") api.open();
    else if (method === "close") api.close();
    else if (method === "toggle") api.toggle();
    else if (method === "setLocale" && typeof args[0] === "string") api.setLocale(args[0]);
    else if (method === "on" && typeof args[0] === "string" && typeof args[1] === "function") {
      api.on(args[0] as AtlasChatEvent, args[1] as () => void);
    }
  }
}
