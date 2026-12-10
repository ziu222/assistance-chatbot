import { Bot, PanelRightClose, PanelRightOpen, ShieldAlert, UserCheck } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import {
  useCloseConversation,
  useConversation,
  useEraseCustomerPii,
  useReopenConversation,
  useUpdateConversationLocale,
} from "../../entities/conversation/api";
import { channelLabel } from "../../entities/conversation/channel";
import { useOpenHandoff } from "../../entities/handoff/api";
import { useAvailableLocales } from "../../entities/localization/api";
import { useTimeline } from "../../entities/message/api";
import { visiblePending, type DeliveryStatus, type PendingReply } from "../../entities/message/timeline";
import { useReturnToBot } from "../../entities/policy/api";
import { handlingLabel } from "../../entities/policy/form";
import { useMarkRead } from "../../features/mark-conversation-read/useMarkRead";
import { Composer } from "../../features/send-message/Composer";
import { ConversationDiagnosticsCard } from "../../processes/service-desk-workbench/ConversationDiagnosticsCard";
import { UI_LOCALES, useI18n } from "../../shared/i18n";
import { formatTime } from "../../shared/lib/format";
import { ConversationOrderBanner } from "./ConversationOrderBanner";
import { LinkedCustomersBar } from "./LinkedCustomersBar";

export function ConversationWorkspace({
  conversationId,
  canManage = false,
  onSelectConversation,
  onOpenTraceRun,
}: {
  conversationId: string;
  canManage?: boolean;
  onSelectConversation?: (id: string) => void;
  onOpenTraceRun?: (runId: string) => void;
}) {
  const { locale, t } = useI18n();
  const deliveryStatusLabels: Record<DeliveryStatus, string> = {
    pending: t.inbox.deliveryPending,
    delivered: t.inbox.deliveryDelivered,
    failed: t.inbox.deliveryFailed,
  };
  const availableLocales = useAvailableLocales();
  const conversation = useConversation(conversationId);
  const timeline = useTimeline(conversationId);
  const returnToBot = useReturnToBot(conversationId);
  const flag = useOpenHandoff(conversationId);
  const closeConv = useCloseConversation(conversationId);
  const reopenConv = useReopenConversation(conversationId);
  const updateLocale = useUpdateConversationLocale(conversationId);
  const erasePii = useEraseCustomerPii();
  const [confirmErase, setConfirmErase] = useState(false);
  const [eraseWord, setEraseWord] = useState("");
  const [pending, setPending] = useState<PendingReply[]>([]);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const logRef = useRef<HTMLOListElement>(null);
  const atBottom = useRef(true);

  useMarkRead(conversationId, conversation.data?.unread_count);

  const messages = timeline.data ?? [];
  const shownPending = visiblePending(pending, messages);

  // Chỉ tự cuộn khi nhân viên đang ở đáy.
  useLayoutEffect(() => {
    const el = logRef.current;
    if (el && atBottom.current) el.scrollTop = el.scrollHeight;
  }, [messages.length, shownPending.length]);

  if (conversation.isError || timeline.isError)
    return (
      <section className="workspace">
        <p className="state error" role="alert">
          Không tải được hội thoại.
        </p>
      </section>
    );
  if (!conversation.data || !timeline.data)
    return (
      <section className="workspace">
        <p className="state">{t.common.loading}</p>
      </section>
    );

  const c = conversation.data;
  const localeOptions =
    availableLocales.data?.locales.map((l) => ({
      code: l.code,
      label: l.code.toUpperCase(),
    })) ?? UI_LOCALES;

  const initials = (c.customer.display_name || "?")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");

  return (
    <section
      className="workspace !flex-row overflow-hidden"
      aria-label={`Hội thoại với ${c.customer.display_name}`}
    >
      {/* Center Timeline + Composer */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="ws-head justify-between">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)]">
              {initials}
            </span>
            <h2 className="truncate">{c.customer.display_name}</h2>
            <span className={`status ${c.status}`}>
              {c.status === "open" ? t.inbox.statusOpen : t.inbox.statusClosed}
            </span>
            <span className={`channel-badge channel-${c.connection.provider}`}>
              {channelLabel(c.connection.provider)}
            </span>
            <span className={`handling ${c.handling}`}>
              {c.handling === "bot" ? (
                <Bot className="h-3 w-3" />
              ) : (
                <UserCheck className="h-3 w-3" />
              )}
              Đang: {handlingLabel(c.handling)}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <select
              className={`locale-select ${c.locale_source === "staff_override" ? "pinned" : ""}`}
              aria-label={t.inbox.localeOverrideLabel}
              title={
                c.locale_source === "staff_override"
                  ? t.inbox.localePinnedTitle
                  : t.inbox.localeDetectedTitle
              }
              value={c.locale ?? ""}
              disabled={updateLocale.isPending}
              onChange={(e) => updateLocale.mutate(e.target.value || null)}
            >
              <option value="">{t.inbox.localeAuto}</option>
              {localeOptions.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label}
                </option>
              ))}
            </select>

            <button
              type="button"
              aria-label={inspectorOpen ? "Ẩn bảng thông tin" : "Hiện bảng thông tin"}
              title={inspectorOpen ? "Ẩn bảng thông tin" : "Hiện bảng thông tin"}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              onClick={() => setInspectorOpen((v) => !v)}
            >
              {inspectorOpen ? (
                <PanelRightClose className="h-4 w-4" />
              ) : (
                <PanelRightOpen className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <ol
          ref={logRef}
          className="timeline"
          role="log"
          aria-live="polite"
          aria-label="Tin nhắn"
          onScroll={(e) => {
            const el = e.currentTarget;
            atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
          }}
        >
          {messages.map((m) => (
            <li
              key={m.id}
              className={`bubble ${m.direction === "inbound" ? "in" : "out"} ${
                m.sender_type === "system" ? "auto" : m.sender_type === "bot" ? "bot" : ""
              }`}
            >
              <span className="sr-only">
                {m.direction === "inbound"
                  ? "Khách"
                  : m.sender_type === "bot"
                    ? "Trợ lý tự động"
                    : m.sender_type === "system"
                      ? "Tin tự động"
                      : "Nhân viên"}
                :{" "}
              </span>
              {/* chỉ text: React escape; không HTML/markdown (chống stored XSS) */}
              <span className="text">{m.text}</span>
              <span className="meta bubble-meta">
                <time dateTime={m.occurred_at}>
                  {m.sender_type === "system" && "Tin tự động · "}
                  {m.sender_type === "bot" && "Trợ lý tự động · "}
                  {formatTime(m.occurred_at, undefined, locale)}
                </time>
                {m.direction === "outbound" &&
                  m.delivery_status &&
                  m.delivery_status in deliveryStatusLabels && (
                    <>
                      {" · "}
                      <span className={`delivery-status ${m.delivery_status}`}>
                        {deliveryStatusLabels[m.delivery_status]}
                      </span>
                    </>
                  )}
              </span>
            </li>
          ))}
          {shownPending.map((p) => (
            <li key={p.cmid} className={`bubble out ${p.status}`}>
              <span className="text">{p.text}</span>
              <span className="meta">{p.status === "sending" ? "Đang gửi…" : "Chưa gửi được"}</span>
            </li>
          ))}
        </ol>

        <Composer
          key={conversationId}
          conversationId={conversationId}
          disabled={c.status !== "open"}
          provider={c.connection.provider}
          capabilities={c.capabilities}
          replyWindowExpiresAt={c.reply_window_expires_at}
          pending={pending}
          setPending={setPending}
        />
      </div>

      {/* Right Context & Actions Inspector */}
      {inspectorOpen && (
        <aside className="hidden w-72 shrink-0 flex-col gap-4 overflow-y-auto border-l border-[var(--line)] bg-[var(--panel)] p-4 lg:flex">
          <div className="space-y-2 rounded-xl border border-[var(--line)] bg-[var(--bg)] p-3">
            <p className="text-[11px] font-semibold tracking-wider text-[var(--muted)] uppercase">
              {t.inbox.inspectorOverview}
            </p>
            <dl className="space-y-1.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--muted)]">{t.inbox.inspectorChannel}</dt>
                <dd className="font-medium text-[var(--text)]">{channelLabel(c.connection.provider)}</dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--muted)]">{t.inbox.inspectorHandler}</dt>
                <dd className="font-medium text-[var(--text)]">{handlingLabel(c.handling)}</dd>
              </div>
              <div className="flex items-center justify-between gap-2">
                <dt className="text-[var(--muted)]">{t.inbox.inspectorStatus}</dt>
                <dd className="font-medium text-[var(--text)]">
                  {c.status === "open" ? t.inbox.statusOpen : t.inbox.statusClosed}
                </dd>
              </div>
            </dl>
          </div>

          <ConversationDiagnosticsCard
            conversationId={conversationId}
            onOpenTraceRun={onOpenTraceRun}
          />

          <div className="space-y-2">
            <p className="text-[11px] font-semibold tracking-wider text-[var(--muted)] uppercase">
              {t.inbox.inspectorActions}
            </p>
            <div className="grid gap-2">
              {c.handling === "bot" && c.status === "open" && (
                <button
                  type="button"
                  className="h-9 rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-left text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  disabled={flag.isPending}
                  onClick={() => flag.mutate()}
                >
                  {t.inbox.flagHandoff}
                </button>
              )}
              {c.handling !== "bot" && c.status === "open" && (
                <button
                  type="button"
                  className="h-9 rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-left text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  disabled={returnToBot.isPending}
                  onClick={() => returnToBot.mutate(c.version)}
                >
                  {t.inbox.returnToBot}
                </button>
              )}
              {c.status === "open" ? (
                <button
                  type="button"
                  className="h-9 rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-left text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  disabled={closeConv.isPending}
                  onClick={() => closeConv.mutate()}
                >
                  {closeConv.isPending ? t.inbox.closing : t.inbox.closeConversation}
                </button>
              ) : (
                <button
                  type="button"
                  className="h-9 rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-left text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
                  disabled={reopenConv.isPending}
                  onClick={() => reopenConv.mutate()}
                >
                  {reopenConv.isPending ? t.inbox.reopening : t.inbox.reopenConversation}
                </button>
              )}
            </div>
          </div>

          <ConversationOrderBanner key={conversationId} conversationId={conversationId} />
          <LinkedCustomersBar
            key={`links-${c.customer.id}`}
            customerId={c.customer.id}
            onSelectConversation={onSelectConversation}
          />

          {canManage && (
            <div className="mt-auto space-y-2 border-t border-[var(--line)] pt-4">
              <button
                type="button"
                className="flex w-full items-center gap-2 rounded-lg border border-red-500/30 bg-[var(--danger-soft)] px-3 py-2 text-xs font-medium text-[var(--danger)] hover:opacity-90"
                onClick={() => {
                  setConfirmErase((v) => !v);
                  setEraseWord("");
                }}
              >
                <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                Xóa dữ liệu cá nhân
              </button>

              {confirmErase && (
                <div
                  className="window-banner expiring space-y-2.5"
                  role="region"
                  aria-label="Xác nhận xóa dữ liệu cá nhân"
                >
                  <p className="m-0 text-xs leading-relaxed">
                    Xóa vĩnh viễn tên, nội dung tin nhắn và thông tin phiếu đặt hàng của khách này.
                    Gõ <strong>XOA</strong> để xác nhận:
                  </p>
                  <input
                    aria-label="Gõ XOA để xác nhận"
                    className="h-8 w-full text-xs"
                    value={eraseWord}
                    maxLength={10}
                    placeholder="XOA"
                    onChange={(e) => setEraseWord(e.target.value)}
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      className="h-8 flex-1 rounded-md bg-[var(--danger)] px-2.5 text-xs font-semibold text-white"
                      disabled={eraseWord.trim() !== "XOA" || erasePii.isPending}
                      onClick={() =>
                        erasePii.mutate(c.customer.id, {
                          onSuccess: () => {
                            setConfirmErase(false);
                            setEraseWord("");
                          },
                        })
                      }
                    >
                      {erasePii.isPending ? "Đang xóa…" : "Xác nhận xóa"}
                    </button>
                    <button
                      type="button"
                      className="link text-xs"
                      onClick={() => setConfirmErase(false)}
                    >
                      Hủy
                    </button>
                  </div>
                  {erasePii.isError && (
                    <p className="error m-0 text-xs" role="alert">
                      Không xóa được dữ liệu cá nhân. Thử lại sau.
                    </p>
                  )}
                </div>
              )}
            </div>
          )}
        </aside>
      )}
    </section>
  );
}
