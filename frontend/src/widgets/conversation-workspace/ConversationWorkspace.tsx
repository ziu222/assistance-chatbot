import { useLayoutEffect, useRef, useState } from "react";
import {
  useCloseConversation,
  useConversation,
  useEraseCustomerPii,
  useReopenConversation,
  useUpdateConversationLocale,
} from "../../entities/conversation/api";
import { channelLabel } from "../../entities/conversation/channel";
import { useAvailableLocales } from "../../entities/localization/api";
import { useTimeline } from "../../entities/message/api";
import { useOpenHandoff } from "../../entities/handoff/api";
import { useReturnToBot } from "../../entities/policy/api";
import { handlingLabel } from "../../entities/policy/form";
import { visiblePending, type DeliveryStatus, type PendingReply } from "../../entities/message/timeline";
import { useMarkRead } from "../../features/mark-conversation-read/useMarkRead";
import { Composer } from "../../features/send-message/Composer";
import { UI_LOCALES, useI18n } from "../../shared/i18n";
import { formatTime } from "../../shared/lib/format";
import { ConversationOrderBanner } from "./ConversationOrderBanner";
import { LinkedCustomersBar } from "./LinkedCustomersBar";

export function ConversationWorkspace({
  conversationId,
  canManage = false,
  onSelectConversation,
}: {
  conversationId: string;
  canManage?: boolean;
  onSelectConversation?: (id: string) => void;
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
        <p className="state">Đang tải…</p>
      </section>
    );

  const c = conversation.data;
  const localeOptions = availableLocales.data?.locales.map((l) => ({
    code: l.code,
    label: l.code.toUpperCase(),
  })) ?? UI_LOCALES;
  return (
    <section className="workspace" aria-label={`Hội thoại với ${c.customer.display_name}`}>
      <header className="ws-head">
        <h2>{c.customer.display_name}</h2>
        <span className={`status ${c.status}`}>
          {c.status === "open" ? t.inbox.statusOpen : t.inbox.statusClosed}
        </span>
        <span className={`channel-badge channel-${c.connection.provider}`}>
          {channelLabel(c.connection.provider)}
        </span>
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
        <span className={`handling ${c.handling}`}>Đang: {handlingLabel(c.handling)}</span>
        {c.handling === "bot" && c.status === "open" && (
          <button type="button" className="link" disabled={flag.isPending} onClick={() => flag.mutate()}>
            {t.inbox.flagHandoff}
          </button>
        )}
        {c.handling !== "bot" && c.status === "open" && (
          <button
            type="button"
            className="link"
            disabled={returnToBot.isPending}
            onClick={() => returnToBot.mutate(c.version)}
          >
            {t.inbox.returnToBot}
          </button>
        )}
        {c.status === "open" ? (
          <button
            type="button"
            className="link"
            disabled={closeConv.isPending}
            onClick={() => closeConv.mutate()}
          >
            {closeConv.isPending ? t.inbox.closing : t.inbox.closeConversation}
          </button>
        ) : (
          <button
            type="button"
            className="link"
            disabled={reopenConv.isPending}
            onClick={() => reopenConv.mutate()}
          >
            {reopenConv.isPending ? t.inbox.reopening : t.inbox.reopenConversation}
          </button>
        )}
        {canManage && (
          <button
            type="button"
            className="link"
            onClick={() => {
              setConfirmErase((v) => !v);
              setEraseWord("");
            }}
          >
            Xóa dữ liệu cá nhân
          </button>
        )}
      </header>
      <ConversationOrderBanner key={conversationId} conversationId={conversationId} />
      <LinkedCustomersBar
        key={`links-${c.customer.id}`}
        customerId={c.customer.id}
        onSelectConversation={onSelectConversation}
      />
      {canManage && confirmErase && (
        <div className="window-banner expiring" role="region" aria-label="Xác nhận xóa dữ liệu cá nhân">
          <div className="row">
            <span>
              Xóa vĩnh viễn tên, nội dung tin nhắn và thông tin phiếu đặt hàng của khách này. Gõ <strong>XOA</strong> để xác nhận:
            </span>
            <input
              aria-label="Gõ XOA để xác nhận"
              value={eraseWord}
              maxLength={10}
              placeholder="XOA"
              onChange={(e) => setEraseWord(e.target.value)}
            />
            <button
              type="button"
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
            <button type="button" className="link" onClick={() => setConfirmErase(false)}>
              Hủy
            </button>
          </div>
          {erasePii.isError && (
            <p className="error" role="alert">
              Không xóa được dữ liệu cá nhân. Thử lại sau.
            </p>
          )}
        </div>
      )}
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
              {m.direction === "outbound" && m.delivery_status && m.delivery_status in deliveryStatusLabels && (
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
    </section>
  );
}
