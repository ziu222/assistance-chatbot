import { Search } from "lucide-react";
import { useMemo, useState } from "react";
import {
  useConversationList,
  type ConversationQueueFilter,
  type ConversationStatusFilter,
} from "../../entities/conversation/api";
import {
  CHANNEL_FILTERS,
  channelLabel,
  type ChannelProvider,
} from "../../entities/conversation/channel";
import { useWorkbenchSummary } from "../../processes/service-desk-workbench/api";
import { formatLocaleBadge, useI18n } from "../../shared/i18n";
import { formatTime } from "../../shared/lib/format";
import { Skeleton } from "../../shared/ui";

type Props = {
  selectedId: string | null;
  onSelect: (id: string) => void;
  provider: ChannelProvider | null;
  onProviderChange: (provider: ChannelProvider | null) => void;
};

function initialsOf(name: string): string {
  const parts = (name || "?").trim().split(/\s+/);
  return parts
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() ?? "")
    .join("");
}

export function ConversationList({ selectedId, onSelect, provider, onProviderChange }: Props) {
  const { locale, t } = useI18n();
  const [status, setStatus] = useState<ConversationStatusFilter>("open");
  const [queue, setQueue] = useState<ConversationQueueFilter>(null);
  const [query, setQuery] = useState("");
  const summary = useWorkbenchSummary().data;
  const { conversations, isPending, isError, refetch, hasNextPage, fetchNextPage, isFetchingNextPage } =
    useConversationList(provider, status, queue);

  const statusFilters: { id: ConversationStatusFilter; label: string }[] = [
    { id: "open", label: t.inbox.statusOpen },
    { id: "closed", label: t.inbox.statusClosed },
    { id: null, label: t.inbox.statusAll },
  ];

  const queueFilters: { id: ConversationQueueFilter; label: string; count?: number }[] = [
    { id: null, label: "Tất cả", count: summary?.all_open },
    { id: "needs_attention", label: "Cần xử lý", count: summary?.needs_attention },
    { id: "pending_orders", label: "Có đơn chờ", count: summary?.pending_orders },
    { id: "ai_handling", label: "Trợ lý AI", count: summary?.ai_handling },
  ];

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return conversations;
    return conversations.filter(
      (c) =>
        c.customer.display_name.toLowerCase().includes(q) ||
        (c.last_message_preview ?? "").toLowerCase().includes(q),
    );
  }, [conversations, query]);

  return (
    <>
      <div className="border-b border-[var(--line)] px-3 pt-3 pb-2.5">
        <div className="relative">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[var(--muted)]" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Tìm khách hàng hoặc tin nhắn…"
            aria-label="Tìm hội thoại"
            className="h-8 w-full rounded-lg border border-[var(--line)] bg-[var(--surface-subtle)] pr-2.5 pl-8 text-xs"
          />
        </div>
        <div className="channel-filter !px-0 !pt-2" role="group" aria-label="Lọc theo kênh">
          {CHANNEL_FILTERS.map((f) => (
            <button
              key={f.id ?? "all"}
              type="button"
              className={provider === f.id ? "active" : ""}
              aria-pressed={provider === f.id}
              onClick={() => onProviderChange(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className="channel-filter !px-0 !pt-1.5" role="group" aria-label="Lọc theo trạng thái">
          {statusFilters.map((f) => (
            <button
              key={f.id ?? "all"}
              type="button"
              className={status === f.id ? "active" : ""}
              aria-pressed={status === f.id}
              onClick={() => {
                setStatus(f.id);
                if (f.id === "closed") setQueue(null);
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
        {status !== "closed" && (
          <div className="channel-filter !px-0 !pt-1.5" role="group" aria-label="Hàng đợi xử lý">
            {queueFilters.map((q) => (
              <button
                key={q.id ?? "all-queues"}
                type="button"
                className={queue === q.id ? "active" : ""}
                aria-pressed={queue === q.id}
                onClick={() => setQueue(q.id)}
              >
                {q.label}
                {typeof q.count === "number" && q.count > 0 && (
                  <span className="ml-1 tabular-nums opacity-80">({q.count})</span>
                )}
              </button>
            ))}
          </div>
        )}
      </div>

      {isPending ? (
        <div className="space-y-2 p-3" aria-label={t.inbox.loadingConversations}>
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <Skeleton className="h-14 w-full" />
          <p className="sr-only">{t.inbox.loadingConversations}</p>
        </div>
      ) : isError ? (
        <p className="state error" role="alert">
          {t.inbox.loadError}{" "}
          <button type="button" className="link" onClick={() => void refetch()}>
            {t.inbox.retry}
          </button>
        </p>
      ) : !filtered.length ? (
        <p className="state">
          {query.trim()
            ? "Không tìm thấy hội thoại phù hợp."
            : provider
              ? `Chưa có hội thoại nào từ ${channelLabel(provider)}.`
              : t.inbox.emptyAll}
        </p>
      ) : (
        <nav aria-label="Danh sách hội thoại">
          <ul className="conv-list">
            {filtered.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  className={`conv ${c.id === selectedId ? "active" : ""} ${c.unread_count ? "unread" : ""}`}
                  aria-current={c.id === selectedId ? "true" : undefined}
                  onClick={() => onSelect(c.id)}
                >
                  <div className="flex items-start gap-2.5">
                    <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--surface-muted)] text-xs font-semibold text-[var(--text-secondary)]">
                      {initialsOf(c.customer.display_name)}
                    </span>
                    <div className="min-w-0 flex-1 space-y-1">
                      <span className="conv-top">
                        <span className="name">{c.customer.display_name}</span>
                        <time dateTime={c.last_message_at ?? undefined}>
                          {formatTime(c.last_message_at, undefined, locale)}
                        </time>
                      </span>
                      <span className="conv-bottom">
                        <span className="preview">{c.last_message_preview}</span>
                        {c.unread_count > 0 && (
                          <span
                            className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-[var(--accent)] px-1.5 text-[11px] font-semibold text-white tabular-nums"
                            aria-label={`${c.unread_count} tin chưa đọc`}
                          >
                            {c.unread_count}
                          </span>
                        )}
                      </span>
                      <div className="flex items-center gap-1.5 pt-0.5">
                        <span className={`channel-badge channel-${c.connection.provider}`}>
                          {channelLabel(c.connection.provider)}
                        </span>
                        {formatLocaleBadge(c.locale) && (
                          <span
                            className={`locale-badge ${c.locale_source === "staff_override" ? "pinned" : ""}`}
                          >
                            {formatLocaleBadge(c.locale)}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                </button>
              </li>
            ))}
          </ul>
          {hasNextPage && (
            <button type="button" className="more" onClick={() => void fetchNextPage()} disabled={isFetchingNextPage}>
              {isFetchingNextPage ? t.inbox.loadingMore : t.inbox.loadMore}
            </button>
          )}
        </nav>
      )}
    </>
  );
}
