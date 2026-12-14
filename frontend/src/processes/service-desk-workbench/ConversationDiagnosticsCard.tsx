import { Activity, Clock, ExternalLink, PauseCircle, ShieldCheck, SlidersHorizontal, X } from "lucide-react";
import { useState } from "react";
import { evaluateBudgetHealth, formatUsdFromMicro } from "../../shared/domain";
import { useI18n } from "../../shared/i18n";
import { formatTime } from "../../shared/lib/format";
import { cn } from "../../shared/ui";
import { useConversationDiagnostics } from "./api";
import {
  AUTOMATION_STATUS_META,
  BOTTLENECK_META,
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
  const [drawerOpen, setDrawerOpen] = useState(false);

  if (isPending || !data) return null;

  const statusMeta = AUTOMATION_STATUS_META[data.status_code];
  const windowMeta = REPLY_WINDOW_META[data.reply_window_status];
  const reasonText = DIAGNOSTIC_REASON_TEXT[data.reason_code];
  const bottleneck = data.bottleneck ?? "none";
  const bottleneckMeta = BOTTLENECK_META[bottleneck];
  const budget = evaluateBudgetHealth(
    data.daily_cost_cap_micro ?? 0,
    data.spent_today_micro ?? 0,
  );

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

      {bottleneck !== "none" && (
        <div className="flex items-center justify-between gap-2 rounded-lg bg-[var(--panel)] px-2 py-1 text-[11px]">
          <span className="font-medium text-[var(--text)]">{bottleneckMeta.label}</span>
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="inline-flex items-center gap-1 font-medium text-[var(--accent)] hover:underline"
          >
            <SlidersHorizontal className="h-3 w-3" />
            Expert Drawer
          </button>
        </div>
      )}

      {bottleneck === "none" && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => setDrawerOpen(true)}
            className="inline-flex items-center gap-1 text-[11px] font-medium text-[var(--muted)] hover:text-[var(--text)] hover:underline"
          >
            <SlidersHorizontal className="h-3 w-3" />
            Chi tiết chẩn đoán
          </button>
        </div>
      )}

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

      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40" role="dialog" aria-label="Expert Diagnostics Drawer">
          <div className="flex h-full w-full max-w-md flex-col gap-4 overflow-y-auto border-l border-[var(--line)] bg-[var(--panel)] p-5 shadow-xl">
            <div className="flex items-center justify-between border-b border-[var(--line)] pb-3">
              <div>
                <h3 className="text-sm font-semibold text-[var(--text)]">Expert Diagnostics Drawer</h3>
                <p className="text-xs text-[var(--muted)]">Phân tích nút thắt AI · FinOps · Chính sách kênh</p>
              </div>
              <button
                type="button"
                aria-label="Đóng Expert Diagnostics Drawer"
                onClick={() => setDrawerOpen(false)}
                className="rounded-md p-1 text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3 text-xs">
              <div className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3">
                <p className="font-semibold text-[var(--text)]">{statusMeta.label}</p>
                <p className="mt-1 text-[var(--text-secondary)]">{reasonText}</p>
                <p className="mt-2 font-medium text-[var(--muted)]">
                  Mã chẩn đoán: <code>{data.reason_code}</code> · {bottleneckMeta.label}
                </p>
              </div>

              <div className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 space-y-1">
                <p className="font-semibold text-[var(--text)]">Trần tự động hóa theo kênh (ChannelAutopilotCap)</p>
                <p className="text-[var(--text-secondary)]">
                  Mức tối đa hiện tại:{" "}
                  <strong>{data.channel_max_mode === "learning" ? "Learning (ghìm bảo vệ sàn)" : "Autopilot"}</strong>
                </p>
                <p className="text-[var(--muted)]">
                  Khung phản hồi: {windowMeta.label} · Đơn chờ xử lý: {data.pending_order_count}
                </p>
              </div>

              <div className="rounded-lg border border-[var(--line)] bg-[var(--bg)] p-3 space-y-1">
                <p className="font-semibold text-[var(--text)]">Ngân sách AI trong ngày (MicroUsdBudget)</p>
                <p className="text-[var(--text-secondary)] tabular-nums">
                  Đã dùng: <strong>{formatUsdFromMicro(budget.spentMicro)}</strong> /{" "}
                  {budget.status === "unlimited" ? "Không giới hạn" : formatUsdFromMicro(budget.capMicro)} (
                  {budget.utilizationPct}%)
                </p>
                <p className="text-[var(--muted)]">Trạng thái FinOps: {budget.status}</p>
              </div>

              {data.latest_run && onOpenTraceRun && (
                <button
                  type="button"
                  onClick={() => {
                    setDrawerOpen(false);
                    onOpenTraceRun(data.latest_run!.id);
                  }}
                  className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-2 text-xs font-medium text-white"
                >
                  Mở Trace Run #{data.latest_run.id.slice(0, 8)}
                  <ExternalLink className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
