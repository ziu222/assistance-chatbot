import { AlertTriangle, ArrowRight, Sparkles, X } from "lucide-react";
import { useState } from "react";
import type { View } from "../../app/AppShell";
import { cn } from "../../shared/ui";
import { useQuickSetup, useWorkspaceReadiness } from "./api";
import { BLOCKER_COPY, STATE_LABELS } from "./model";

export function WorkspaceStatusBanner({
  canManage,
  onNavigate,
}: {
  canManage: boolean;
  onNavigate: (view: View) => void;
}) {
  const { data } = useWorkspaceReadiness();
  const quickSetup = useQuickSetup();
  const [dismissed, setDismissed] = useState(false);

  if (dismissed || !data || !data.active_blocker) return null;

  // Khi đang chạy nháp bình thường (đủ 5/5 bước) thì không làm phiền trên thanh banner toàn cục.
  if (data.active_blocker.code === "agent_mode_shadow" && data.completed_steps === data.total_steps) {
    return null;
  }

  const blocker = BLOCKER_COPY[data.active_blocker.code];
  const stateInfo = STATE_LABELS[data.operational_state];
  const isWarn = stateInfo.tone === "warn" || data.active_blocker.code === "daily_budget_exhausted";

  return (
    <div
      role="region"
      aria-label="Trạng thái vận hành Trợ lý AI"
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 border-b px-4 py-2 text-xs",
        isWarn
          ? "border-amber-500/25 bg-amber-500/10 text-amber-900 dark:text-amber-200"
          : "border-[var(--line)] bg-[var(--accent-soft)]/70 text-[var(--text)]",
      )}
    >
      <div className="flex min-w-0 items-center gap-2.5">
        <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--accent)]" />
        <div className="min-w-0">
          <strong className="font-semibold">{blocker.title}:</strong>{" "}
          <span className="text-[var(--text-secondary)]">{blocker.explanation}</span>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-2">
        {canManage && data.active_blocker.can_quick_fix && data.can_run_quick_setup && (
          <button
            type="button"
            disabled={quickSetup.isPending}
            onClick={() => quickSetup.mutate({})}
            className="inline-flex h-7 items-center gap-1.5 rounded-md bg-[var(--accent)] px-2.5 text-xs font-medium text-white hover:opacity-95 disabled:opacity-60"
          >
            <Sparkles className="h-3.5 w-3.5" />
            {quickSetup.isPending ? "Đang thiết lập…" : "Thiết lập nhanh 1 chạm"}
          </button>
        )}
        <button
          type="button"
          onClick={() => onNavigate(data.active_blocker!.target_view)}
          className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--line-strong)] bg-[var(--panel)] px-2.5 text-xs font-medium text-[var(--text)] hover:bg-[var(--surface-hover)]"
        >
          {blocker.actionLabel}
          <ArrowRight className="h-3 w-3" />
        </button>
        <button
          type="button"
          aria-label="Ẩn thông báo trạng thái"
          onClick={() => setDismissed(true)}
          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
