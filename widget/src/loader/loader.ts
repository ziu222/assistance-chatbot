// Chạy trên trang của khách hàng:
//   <script src="https://<host>/widget/loader.js" data-key="wpk_xxx" async></script>
// Chỉ tạo nút nổi + iframe. Không dependency, không chạm CSS/JS của trang (Shadow DOM đóng),
// postMessage chỉ truyền loại sự kiện (open/close/unread); token sống trong iframe, không bao giờ đi qua đây.

import {
  buildFrameUrl,
  createEventBus,
  parseLoaderLang,
  parseLoaderOptions,
  replayQueue,
  resolveInlineContainer,
  type AtlasChatApi,
} from "./options";

type AtlasChatStub = Partial<AtlasChatApi> & { q?: unknown[] };
type AtlasWindow = Window & {
  __atlasWebchat?: boolean;
  AtlasChat?: AtlasChatStub;
};

(() => {
  const w = window as AtlasWindow;
  const script = document.currentScript as HTMLScriptElement | null;
  const key = script?.dataset.key;
  if (!script || !key || w.__atlasWebchat) return; // nhúng hai lần: bỏ qua lần sau
  w.__atlasWebchat = true;

  const origin = new URL(script.src).origin; // backend phục vụ loader cũng phục vụ iframe
  const opts = parseLoaderOptions(script.dataset);
  const bus = createEventBus();
  const pendingQueue = w.AtlasChat?.q;

  const mount = () => {
    const inlineTarget =
      opts.mode === "inline" ? resolveInlineContainer(opts.target, document) : null;
    const isInline = Boolean(inlineTarget);

    if (opts.mode === "inline" && !inlineTarget) {
      console.warn(
        `[AtlasChat] data-target="${opts.target ?? ""}" not found; falling back to floating mode.`,
      );
    }

    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "closed" });

    let frame: HTMLIFrameElement | null = null;
    let isOpen = false;
    let button: HTMLButtonElement | null = null;
    let currentLang = opts.lang;

    if (isInline && inlineTarget) {
      root.innerHTML = `
        <style>
          :host { all: initial; display: block; width: 100%; height: 100%; min-height: ${opts.height}; }
          .frame { width: 100%; height: 100%; min-height: ${opts.height}; border: 0; border-radius: 12px;
            display: block; background: #fff; }
        </style>`;
      frame = document.createElement("iframe");
      frame.className = "frame";
      frame.title = opts.label;
      frame.src = buildFrameUrl(origin, key, currentLang);
      frame.setAttribute("referrerpolicy", "strict-origin");
      root.appendChild(frame);
      isOpen = true;
      inlineTarget.appendChild(host);
    } else {
      const side = opts.position;
      const offsetPx = `${opts.offset}px`;
      const frameBottomPx = `${opts.offset + 68}px`;
      root.innerHTML = `
        <style>
          :host { all: initial; }
          .btn { position: fixed; ${side}: ${offsetPx}; bottom: ${offsetPx}; z-index: 2147483646;
            width: 56px; height: 56px; border: 0; border-radius: 50%; cursor: pointer;
            background: #0b6e4f; color: #fff; box-shadow: 0 4px 14px rgb(0 0 0 / .25); }
          .btn:focus-visible { outline: 3px solid #1a73e8; outline-offset: 3px; }
          .btn svg { width: 26px; height: 26px; fill: currentColor; }
          .frame { position: fixed; ${side}: ${offsetPx}; bottom: ${frameBottomPx}; z-index: 2147483647;
            width: 380px; height: min(600px, calc(100vh - 110px)); border: 0; border-radius: 16px;
            box-shadow: 0 8px 30px rgb(0 0 0 / .25); background: #fff; display: none; }
          .frame.open { display: block; }
          @media (max-width: 480px) {
            .frame { inset: 0; width: 100%; height: 100%; border-radius: 0; }
            .frame.open + .btn, .btn.hidden { display: none; }
          }
          @media (prefers-reduced-motion: reduce) {
            .btn, .frame { transition: none; }
          }
        </style>
        <button class="btn" type="button" aria-expanded="false"></button>`;
      button = root.querySelector("button") as HTMLButtonElement;
      button.setAttribute("aria-label", opts.label);
      button.innerHTML =
        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H8l-4 4V6a2 2 0 0 1 2-2z"/></svg>';
      document.body.appendChild(host);
    }

    // Tạo iframe khi mở lần đầu (chế độ floating): trang không dùng chat thì không tải gì thêm.
    const ensureFrame = (): HTMLIFrameElement => {
      if (frame) return frame;
      frame = document.createElement("iframe");
      frame.className = "frame";
      frame.title = opts.label;
      frame.src = buildFrameUrl(origin, key, currentLang);
      frame.setAttribute("referrerpolicy", "strict-origin");
      root.insertBefore(frame, button);
      return frame;
    };

    const setOpen = (open: boolean) => {
      if (isInline) {
        if (open && frame) {
          frame.contentWindow?.postMessage({ type: "atlas:open" }, origin);
          bus.emit("open");
        }
        return;
      }
      if (open === isOpen && (open || !frame)) return;
      isOpen = open;
      const f = ensureFrame();
      f.classList.toggle("open", open);
      button?.classList.toggle("hidden", open);
      button?.setAttribute("aria-expanded", String(open));
      if (open) {
        const focus = () => f.contentWindow?.postMessage({ type: "atlas:open" }, origin);
        f.addEventListener("load", focus, { once: true });
        focus();
        bus.emit("open");
      } else {
        button?.focus();
        bus.emit("close");
      }
    };

    button?.addEventListener("click", () => setOpen(!isOpen));

    // Nút tự gắn trên trang chủ: phần tử có `data-atlas-open` bấm vào là mở chat.
    document.addEventListener("click", (e: MouseEvent) => {
      const target = e.target as Element | null;
      if (target?.closest?.("[data-atlas-open]")) setOpen(true);
    });

    window.addEventListener("message", (e: MessageEvent) => {
      // Chỉ tin đúng iframe của mình, đúng origin backend.
      if (!frame || e.source !== frame.contentWindow || e.origin !== origin) return;
      if (e.data?.type === "atlas:close") setOpen(false);
      else if (e.data?.type === "atlas:unread" && !isOpen) bus.emit("unread");
    });

    const setLocale = (code: string) => {
      const next = parseLoaderLang(code);
      if (next === null && code.trim().toLowerCase() !== "auto") return;
      currentLang = next;
      if (!frame) return;
      const send = () =>
        frame?.contentWindow?.postMessage({ type: "atlas:set_locale", locale: next ?? "auto" }, origin);
      frame.addEventListener("load", send, { once: true });
      send();
    };

    const api: AtlasChatApi = {
      open: () => setOpen(true),
      close: () => setOpen(false),
      toggle: () => setOpen(!isOpen),
      setLocale,
      on: bus.on,
    };
    w.AtlasChat = api;

    replayQueue(api, pendingQueue);
    if (!isInline && opts.open) setOpen(true);
  };

  if (opts.mode === "inline" && document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mount, { once: true });
  } else {
    mount();
  }
})();
