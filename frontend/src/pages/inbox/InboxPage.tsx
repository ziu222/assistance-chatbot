import { ArrowRight, CheckCircle2, Circle, MessageSquare, Sparkles } from "lucide-react";
import type { View } from "../../app/AppShell";
import type { ChannelProvider } from "../../entities/conversation/channel";
import { useQuickSetup, useWorkspaceReadiness } from "../../processes/workspace-readiness/api";
import { BLOCKER_COPY, CHECKLIST_COPY, STATE_LABELS } from "../../processes/workspace-readiness/model";
import { useI18n } from "../../shared/i18n";
import { ConversationWorkspace } from "../../widgets/conversation-workspace/ConversationWorkspace";
import { ConversationList } from "../../widgets/inbox-layout/ConversationList";

export function InboxPage({
  selectedId,
  onSelect,
  provider,
  onProviderChange,
  canManage = false,
  onNavigate,
  onOpenTraceRun,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
  provider: ChannelProvider | null;
  onProviderChange: (provider: ChannelProvider | null) => void;
  canManage?: boolean;
  onNavigate?: (view: View) => void;
  onOpenTraceRun?: (runId: string) => void;
}) {
  const { t } = useI18n();
  const readiness = useWorkspaceReadiness();
  const quickSetup = useQuickSetup();
  const data = readiness.data;

  return (
    <>
      <aside className="sidebar">
        <ConversationList
          selectedId={selectedId}
          onSelect={onSelect}
          provider={provider}
          onProviderChange={onProviderChange}
        />
      </aside>
      {selectedId ? (
        <ConversationWorkspace
          key={selectedId}
          conversationId={selectedId}
          canManage={canManage}
          onSelectConversation={onSelect}
          onOpenTraceRun={onOpenTraceRun}
        />
      ) : (
        <section className="workspace flex items-center justify-center overflow-y-auto p-6 sm:p-10">
          <div className="w-full max-w-xl space-y-5">
            <div className="flex flex-col items-center text-center">
              <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--accent)]">
                <MessageSquare className="h-5 w-5" />
              </span>
              <p className="text-base font-semibold text-[var(--text)]">
                Chọn một hội thoại để xem.
              </p>
              <p className="mt-1 max-w-md text-xs text-[var(--muted)]">
                {data?.active_blocker
                  ? BLOCKER_COPY[data.active_blocker.code].explanation
                  : t.onboarding.subtitle}
              </p>
            </div>

            {onNavigate && data && (
              <div className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-5">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="text-sm font-semibold text-[var(--text)]">
                        Trạng thái sẵn sàng của cửa hàng
                      </h3>
                      <span className="rounded-full bg-[var(--accent-soft)] px-2 py-0.5 text-[11px] font-semibold text-[var(--accent)] tabular-nums">
                        {data.completed_steps}/{data.total_steps}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-[var(--muted)]">
                      {STATE_LABELS[data.operational_state].label} · Ngân sách hôm nay:{" "}
                      <span className="font-medium tabular-nums text-[var(--text)]">
                        {data.budget.spent_usd} / {data.budget.cap_usd}
                      </span>
                    </p>
                  </div>

                  {canManage && data.can_run_quick_setup && (
                    <button
                      type="button"
                      disabled={quickSetup.isPending}
                      onClick={() => quickSetup.mutate({})}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 text-xs font-medium text-white hover:opacity-95 disabled:opacity-60"
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      {quickSetup.isPending ? "Đang thiết lập…" : "Thiết lập tự động 1 chạm"}
                    </button>
                  )}
                </div>

                <div className="divide-y divide-[var(--line)] border-t border-[var(--line)]">
                  {data.checklist.map((item) => {
                    const copy = CHECKLIST_COPY[item.id];
                    const hidden = item.target_view === "channels" && !canManage;
                    return (
                      <div
                        key={item.id}
                        className="flex items-center justify-between gap-3 py-3 last:pb-0"
                      >
                        <div className="flex min-w-0 items-start gap-2.5">
                          {item.done ? (
                            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)]" />
                          ) : (
                            <Circle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--muted)]" />
                          )}
                          <div className="min-w-0">
                            <p className="text-xs font-medium text-[var(--text)]">
                              {copy.title}{" "}
                              {item.id === "knowledge" && (
                                <span className="text-[var(--muted)] tabular-nums">
                                  ({item.current_value}/{item.target_value})
                                </span>
                              )}
                            </p>
                            <p className="text-[11px] text-[var(--muted)]">{copy.description}</p>
                          </div>
                        </div>

                        {!hidden && (
                          <button
                            type="button"
                            onClick={() => onNavigate(item.target_view)}
                            className="inline-flex h-7 shrink-0 items-center gap-1 rounded-md border border-[var(--line-strong)] bg-[var(--panel)] px-2.5 text-[11px] font-medium text-[var(--text)] hover:border-[var(--accent)] hover:text-[var(--accent)]"
                          >
                            {copy.actionLabel}
                            <ArrowRight className="h-3 w-3" />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </>
  );
}
