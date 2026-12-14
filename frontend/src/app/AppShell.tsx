import {
  Activity,
  BookOpen,
  Bot,
  ChevronLeft,
  ChevronRight,
  GitCompare,
  GraduationCap,
  Inbox,
  LifeBuoy,
  Menu,
  Moon,
  Radio,
  ShoppingBag,
  SlidersHorizontal,
  Sun,
  X,
} from "lucide-react";
import { useEffect, useState, type ComponentType } from "react";
import { parseChannelProvider, type ChannelProvider } from "../entities/conversation/channel";
import { useHandoffs } from "../entities/handoff/api";
import type { Me } from "../features/authenticate-user/api";
import { useLogout, useUpdateUiLocale } from "../features/authenticate-user/api";
import { AgentPage } from "../pages/agent/AgentPage";
import { ChannelsPage } from "../pages/channels/ChannelsPage";
import { InboxPage } from "../pages/inbox/InboxPage";
import { KnowledgePage } from "../pages/knowledge/KnowledgePage";
import { LearningPage } from "../pages/learning/LearningPage";
import { OrdersPage } from "../pages/orders/OrdersPage";
import { PolicyPage } from "../pages/policy/PolicyPage";
import { QueuePage } from "../pages/queue/QueuePage";
import { ShadowPage } from "../pages/shadow/ShadowPage";
import { TracePage } from "../pages/trace/TracePage";
import { I18nProvider, normalizeUiLocale, UI_LOCALES, useI18n } from "../shared/i18n";
import { useEventSignals } from "../shared/lib/useEventSignals";
import { cn, useTheme } from "../shared/ui";
import { WorkspaceStatusBanner } from "../processes/workspace-readiness/WorkspaceStatusBanner";

// Màn hình, hội thoại và run đang chọn nằm trên URL để reload/chia sẻ link giữ nguyên chỗ.
export type View =
  | "inbox"
  | "queue"
  | "orders"
  | "agent"
  | "channels"
  | "policy"
  | "knowledge"
  | "learning"
  | "shadow"
  | "trace";

type NavGroup = "operations" | "setup" | "advanced";

interface ViewSpec {
  id: View;
  group: NavGroup;
  icon: ComponentType<{ className?: string }>;
  manageOnly?: boolean;
}

const VIEWS: ViewSpec[] = [
  { id: "inbox", group: "operations", icon: Inbox },
  { id: "queue", group: "operations", icon: LifeBuoy },
  { id: "orders", group: "operations", icon: ShoppingBag },
  { id: "knowledge", group: "setup", icon: BookOpen },
  { id: "agent", group: "setup", icon: Bot },
  { id: "policy", group: "setup", icon: SlidersHorizontal },
  { id: "channels", group: "setup", icon: Radio, manageOnly: true },
  { id: "learning", group: "advanced", icon: GraduationCap },
  { id: "shadow", group: "advanced", icon: GitCompare },
  { id: "trace", group: "advanced", icon: Activity },
];

const GROUPS: NavGroup[] = ["operations", "setup", "advanced"];

const param = (name: string) => new URLSearchParams(location.search).get(name);
const readView = (): View => VIEWS.find((v) => v.id === param("view"))?.id ?? "inbox";
const readProvider = (): ChannelProvider | null => parseChannelProvider(param("provider"));
const inboxUrl = (provider: ChannelProvider | null, c: string | null) => {
  const sp = new URLSearchParams();
  if (provider) sp.set("provider", provider);
  if (c) sp.set("c", c);
  const q = sp.toString();
  return q ? `?${q}` : "?";
};

export function AppShell({ me, onUnauthorized }: { me: Me; onUnauthorized: () => void }) {
  const uiLocale = normalizeUiLocale(me.user.ui_locale);
  return (
    <I18nProvider locale={uiLocale}>
      <AppShellContent me={me} onUnauthorized={onUnauthorized} />
    </I18nProvider>
  );
}

function AppShellContent({ me, onUnauthorized }: { me: Me; onUnauthorized: () => void }) {
  const { locale, t } = useI18n();
  const { theme, toggleTheme } = useTheme();
  const [view, setView] = useState<View>(readView);
  const [selected, setSelected] = useState<string | null>(() => param("c"));
  const [provider, setProvider] = useState<ChannelProvider | null>(readProvider);
  const [run, setRun] = useState<string | null>(() => param("run"));
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const live = useEventSignals(onUnauthorized);
  const logout = useLogout();
  const updateUiLocale = useUpdateUiLocale();
  const waiting = useHandoffs().data?.items.filter((h) => h.status === "open").length ?? 0;
  const canManage = me.role === "owner" || me.role === "admin";

  useEffect(() => {
    const onPop = () => {
      setView(readView());
      setSelected(param("c"));
      setProvider(readProvider());
      setRun(param("run"));
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const go = (next: View) => {
    history.pushState(null, "", next === "inbox" ? "?" : `?view=${next}`);
    setView(next);
    setSelected(null);
    setProvider(null);
    setRun(null);
    setMobileOpen(false);
  };
  const select = (id: string) => {
    history.pushState(null, "", inboxUrl(provider, id));
    setSelected(id);
  };
  const selectProvider = (next: ChannelProvider | null) => {
    history.pushState(null, "", inboxUrl(next, selected));
    setProvider(next);
  };
  const openConversation = (id: string) => {
    history.pushState(null, "", inboxUrl(null, id));
    setView("inbox");
    setProvider(null);
    setSelected(id);
  };
  const selectRun = (id: string | null) => {
    history.pushState(null, "", id ? `?view=trace&run=${encodeURIComponent(id)}` : "?view=trace");
    setView("trace");
    setRun(id);
  };

  const groupLabel: Record<NavGroup, string> = {
    operations: t.topbar.groupOperations,
    setup: t.topbar.groupSetup,
    advanced: t.topbar.groupAdvanced,
  };

  const roleLabel =
    me.role === "owner"
      ? t.topbar.roleOwner
      : me.role === "admin"
        ? t.topbar.roleAdmin
        : t.topbar.roleStaff;

  const visibleViews = VIEWS.filter((v) => !v.manageOnly || canManage);
  const initials = (me.user.display_name || "A")
    .split(/\s+/)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase() ?? "")
    .join("");

  return (
    <div className="flex h-full w-full overflow-hidden bg-[var(--bg)] text-[var(--text)]">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/40 lg:hidden"
          aria-hidden="true"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Left Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex flex-col border-r border-[var(--line)] bg-[var(--panel)] transition-all duration-200 lg:static",
          collapsed ? "w-16" : "w-60",
          mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0",
        )}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--line)] px-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[var(--accent)] text-sm font-bold text-white">
              A
            </span>
            {!collapsed && (
              <div className="min-w-0">
                <strong className="block truncate text-sm font-semibold text-[var(--text)]">
                  {me.tenant.name}
                </strong>
                <span className="block text-[11px] text-[var(--muted)]">Atlas AI</span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="hidden h-7 w-7 items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)] lg:inline-flex"
            aria-label={collapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng"}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
          <button
            type="button"
            className="inline-flex h-7 w-7 items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-hover)] lg:hidden"
            aria-label="Đóng thanh điều hướng"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav aria-label="Màn hình" className="flex-1 space-y-5 overflow-y-auto px-2.5 py-3.5">
          {GROUPS.map((grp) => {
            const items = visibleViews.filter((v) => v.group === grp);
            if (items.length === 0) return null;
            return (
              <div key={grp} className="space-y-1">
                {!collapsed && (
                  <p className="px-2.5 pb-1 text-[11px] font-semibold tracking-wider text-[var(--muted)] uppercase">
                    {groupLabel[grp]}
                  </p>
                )}
                {items.map((v) => {
                  const Icon = v.icon;
                  const active = v.id === view;
                  return (
                    <button
                      key={v.id}
                      type="button"
                      title={t.navDescriptions[v.id]}
                      className={cn(
                        "flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm font-medium transition-colors",
                        active
                          ? "bg-[var(--accent-soft)] text-[var(--accent)]"
                          : "text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]",
                        collapsed && "justify-center px-0",
                      )}
                      aria-current={active ? "page" : undefined}
                      onClick={() => go(v.id)}
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      {!collapsed && <span className="truncate">{t.nav[v.id]}</span>}
                      {v.id === "queue" && waiting > 0 && (
                        <span
                          className={cn(
                            "ml-auto inline-flex min-w-5 items-center justify-center rounded-full bg-amber-500/20 px-1.5 text-xs font-semibold tabular-nums text-amber-700 dark:text-amber-300",
                            collapsed && "ml-0",
                          )}
                        >
                          {waiting}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="border-t border-[var(--line)] p-2.5">
          <div className={cn("flex items-center gap-2.5 rounded-lg p-1.5", collapsed && "justify-center")}>
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-xs font-semibold text-[var(--accent)]">
              {initials}
            </span>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-medium text-[var(--text)]">
                  {me.user.display_name}
                </p>
                <p className="truncate text-[11px] text-[var(--muted)]">{roleLabel}</p>
              </div>
            )}
          </div>
        </div>
      </aside>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex min-h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--line)] bg-[var(--panel)] px-4 py-2">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-[var(--muted)] hover:bg-[var(--surface-hover)] lg:hidden"
              aria-label="Mở thanh điều hướng"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h2 className="truncate text-sm font-semibold text-[var(--text)]">{t.nav[view]}</h2>
              <p className="hidden truncate text-xs text-[var(--muted)] md:block">
                {t.navDescriptions[view]}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            <span
              className={cn(
                "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium",
                live
                  ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                  : "bg-amber-500/15 text-amber-700 dark:text-amber-300",
              )}
              role="status"
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  live ? "bg-emerald-500" : "animate-pulse bg-amber-500",
                )}
              />
              {live ? t.topbar.online : t.topbar.reconnecting}
            </span>

            <select
              className="h-8 rounded-lg border border-[var(--line)] bg-[var(--panel)] px-2 text-xs font-medium text-[var(--text)]"
              aria-label={t.topbar.uiLanguage}
              value={locale}
              disabled={updateUiLocale.isPending}
              onChange={(e) => updateUiLocale.mutate(e.target.value)}
            >
              {UI_LOCALES.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label}
                </option>
              ))}
            </select>

            <button
              type="button"
              aria-label={t.topbar.toggleTheme}
              title={t.topbar.toggleTheme}
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              onClick={toggleTheme}
            >
              {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>

            <button
              type="button"
              className="inline-flex h-8 items-center rounded-lg border border-[var(--line)] bg-[var(--panel)] px-2.5 text-xs font-medium text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
              onClick={() => logout.mutate()}
            >
              {t.topbar.logout}
            </button>
          </div>
        </header>

        <WorkspaceStatusBanner canManage={canManage} onNavigate={go} />

        <div className="atlas-shell-content min-h-0 flex-1 overflow-hidden">
          {view === "inbox" && (
            <div className="inbox h-full">
              <InboxPage
                selectedId={selected}
                onSelect={select}
                provider={provider}
                onProviderChange={selectProvider}
                canManage={canManage}
                onNavigate={go}
                onOpenTraceRun={selectRun}
              />
            </div>
          )}
          {view === "queue" && (
            <main className="admin-main">
              <QueuePage onOpen={openConversation} />
            </main>
          )}
          {view === "orders" && (
            <main className="admin-main">
              <OrdersPage canManage={canManage} />
            </main>
          )}
          {view === "agent" && (
            <main className="admin-main">
              <AgentPage canManage={canManage} isOwner={me.role === "owner"} />
            </main>
          )}
          {view === "channels" && (
            <main className="admin-main">
              <ChannelsPage canManage={canManage} />
            </main>
          )}
          {view === "policy" && (
            <main className="admin-main">
              <PolicyPage canManage={canManage} />
            </main>
          )}
          {view === "knowledge" && (
            <main className="admin-main">
              <KnowledgePage canManage={canManage} />
            </main>
          )}
          {view === "learning" && (
            <main className="admin-main">
              <LearningPage canManage={canManage} onOpenConversation={openConversation} />
            </main>
          )}
          {view === "shadow" && (
            <main className="admin-main">
              {canManage ? (
                <ShadowPage isOwner={me.role === "owner"} />
              ) : (
                <p className="muted">Chỉ chủ shop/admin gán nhãn.</p>
              )}
            </main>
          )}
          {view === "trace" && (
            <main className="admin-main wide">
              <TracePage selected={run} onSelect={selectRun} />
            </main>
          )}
        </div>
      </div>
    </div>
  );
}
