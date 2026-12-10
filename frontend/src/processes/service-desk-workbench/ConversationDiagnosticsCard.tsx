import { Activity, Clock, ExternalLink, PauseCircle, ShieldCheck } from "lucide-react";
import { useI18n } from "../../shared/i18n";
import { formatTime } from "../../shared/lib/format";
import { cn } from "../../shared/ui";
import { useConversationDiagnostics } from "./api";
import {
  AUTOMATION_STATUS_META,
  DIAGNOSTIC_REASON_TEXT,
  REPLY_WINDOW_META,
  formatIntentLabel,
  formatRunStatusLabel,
} from "./model";

export function ConversationDiagnosticsCard({
  conversationId,
  onOpenTraceRun,
}: {
  conversationId: string;
  onOpenTraceRun?: (runId: string) => void;
}) {
  const { locale } = useI18n();
  const { data, isPending } = useConversationDiagnostics(conversationId);

  if (isPending || !data) return null;

  const statusMeta = AUTOMATION_STATUS_META[data.status_code];
  const windowMeta = REPLY_WINDOW_META[data.reply_window_status];
  const reasonText = DIAGNOSTIC_REASON_TEXT[data.reason_code];

  const badgeClass =
    statusMeta.tone === "success"
      ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
      : statusMeta.tone === "info"
        ? "bg-sky-500/15 text-sky-700 dark:text-sky-300"
        : "bg-amber-500/15 text-amber-700 dark:text-amber-300";

  return (
    <section
      aria-label="Chẩn đoán trạng thái Trợ lý AI"
      className="space-y-2.5 rounded-xl border border-[var(--line)] bg-[var(--bg)] p-3"
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] font-semibold tracking-wider text-[var(--muted)] uppercase">
          Trạng thái tự động hóa
        </p>
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
            badgeClass,
          )}
        >
          {data.automation_active ? (
            <ShieldCheck className="h-3 w-3" />
          ) : (
            <PauseCircle className="h-3 w-3" />
          )}
          {statusMeta.label}
        </span>
      </div>

      <p className="text-xs leading-relaxed text-[var(--text-secondary)]">{reasonText}</p>

      <dl className="space-y-1.5 border-t border-[var(--line)] pt-2 text-xs">
        <div className="flex items-start justify-between gap-2">
          <dt className="flex items-center gap-1 text-[var(--muted)]">
            <Clock className="h-3 w-3 shrink-0" />
            Khung phản hồi
          </dt>
          <dd className="text-right font-medium text-[var(--text)]">
            {windowMeta.label}
            {data.reply_window_expires_at && data.reply_window_status !== "unlimited" && (
              <span className="block text-[11px] font-normal text-[var(--muted)] tabular-nums">
                Đến {formatTime(data.reply_window_expires_at, undefined, locale)}
              </span>
            )}
          </dd>
        </div>

        {data.latest_run && (
          <div className="space-y-1 border-t border-[var(--line)] pt-2">
            <div className="flex items-center justify-between gap-2">
              <dt className="flex items-center gap-1 text-[var(--muted)]">
                <Activity className="h-3 w-3 shrink-0" />
                Lượt xử lý gần nhất
              </dt>
              <dd className="font-medium text-[var(--text)]">
                {formatRunStatusLabel(data.latest_run.status)}
              </dd>
            </div>
            <div className="flex items-center justify-between gap-2 text-[11px] text-[var(--muted)]">
              <span>Phân loại: {formatIntentLabel(data.latest_run.intent)}</span>
              {onOpenTraceRun && (
                <button
                  type="button"
                  onClick={() => onOpenTraceRun(data.latest_run!.id)}
                  className="inline-flex items-center gap-1 font-medium text-[var(--accent)] hover:underline"
                >
                  Xem nhật ký chi tiết
                  <ExternalLink className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>
        )}
      </dl>
    </section>
  );
}
