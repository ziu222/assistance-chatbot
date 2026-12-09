import { ArrowRight, BookOpen, Bot, MessageSquare, Radio } from "lucide-react";
import type { View } from "../../app/AppShell";
import type { ChannelProvider } from "../../entities/conversation/channel";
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
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
  provider: ChannelProvider | null;
  onProviderChange: (provider: ChannelProvider | null) => void;
  canManage?: boolean;
  onNavigate?: (view: View) => void;
}) {
  const { t } = useI18n();

  const allSteps: {
    icon: typeof BookOpen;
    title: string;
    desc: string;
    action: string;
    target: View;
    show: boolean;
  }[] = [
    {
      icon: BookOpen,
      title: t.onboarding.step1Title,
      desc: t.onboarding.step1Desc,
      action: t.onboarding.step1Action,
      target: "knowledge",
      show: true,
    },
    {
      icon: Bot,
      title: t.onboarding.step2Title,
      desc: t.onboarding.step2Desc,
      action: t.onboarding.step2Action,
      target: "agent",
      show: true,
    },
    {
      icon: Radio,
      title: t.onboarding.step3Title,
      desc: t.onboarding.step3Desc,
      action: t.onboarding.step3Action,
      target: "channels",
      show: canManage,
    },
  ];
  const steps = allSteps.filter((s) => s.show);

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
        />
      ) : (
        <section className="workspace flex items-center justify-center overflow-y-auto p-6 sm:p-10">
          <div className="w-full max-w-xl space-y-6">
            <div className="flex flex-col items-center text-center">
              <span className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--line)] bg-[var(--panel)] text-[var(--accent)]">
                <MessageSquare className="h-5 w-5" />
              </span>
              <p className="text-base font-semibold text-[var(--text)]">
                Chọn một hội thoại để xem.
              </p>
              <p className="mt-1 max-w-md text-xs text-[var(--muted)]">
                {t.onboarding.subtitle}
              </p>
            </div>

            {onNavigate && (
              <div className="rounded-xl border border-[var(--line)] bg-[var(--panel)] p-4 sm:p-5">
                <h3 className="text-sm font-semibold text-[var(--text)]">
                  {t.onboarding.heading}
                </h3>
                <div className="mt-3 divide-y divide-[var(--line)]">
                  {steps.map((step) => {
                    const Icon = step.icon;
                    return (
                      <div
                        key={step.target}
                        className="flex items-start justify-between gap-4 py-3.5 first:pt-1 last:pb-1"
                      >
                        <div className="flex min-w-0 items-start gap-3">
                          <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent-soft)] text-[var(--accent)]">
                            <Icon className="h-4 w-4" />
                          </span>
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-[var(--text)]">{step.title}</p>
                            <p className="mt-0.5 text-xs leading-relaxed text-[var(--muted)]">
                              {step.desc}
                            </p>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => onNavigate(step.target)}
                          className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-xs font-medium text-[var(--text)] transition-colors hover:border-[var(--accent)] hover:text-[var(--accent)]"
                        >
                          {step.action}
                          <ArrowRight className="h-3.5 w-3.5" />
                        </button>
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
