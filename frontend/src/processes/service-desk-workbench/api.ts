import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";

export type AutomationStatusCode =
  | "active_autopilot"
  | "active_learning"
  | "active_shadow"
  | "paused";

export type ConversationReasonCode =
  | "conversation_closed"
  | "staff_handling"
  | "waiting_human_handoff"
  | "tenant_ai_disabled"
  | "daily_budget_exhausted"
  | "no_agent_on_channel"
  | "agent_mode_manual"
  | "provider_auth_expired"
  | "reply_window_expired"
  | "marketplace_link_restricted"
  | "duplicate_reply_24h"
  | "channel_capped_to_learning"
  | "shadow_draft_only"
  | "learning_assisted"
  | "autopilot_enabled";

export type BottleneckCode = "none" | "ai" | "budget" | "channel_policy";

export type ReplyWindowStatus = "unlimited" | "open" | "expiring_soon" | "expired";

export interface WorkbenchSummaryDto {
  all_open: number;
  needs_attention: number;
  pending_orders: number;
  ai_handling: number;
  closed: number;
}

export interface ConversationDiagnosticsDto {
  automation_active: boolean;
  status_code: AutomationStatusCode;
  reason_code: ConversationReasonCode;
  bottleneck?: BottleneckCode;
  channel_max_mode?: "autopilot" | "learning";
  daily_cost_cap_micro?: number;
  spent_today_micro?: number;
  reply_window_status: ReplyWindowStatus;
  reply_window_expires_at: string | null;
  open_handoff_reason: string | null;
  pending_order_count: number;
  latest_run: {
    id: string;
    status: string;
    intent: string | null;
    started_at: string | null;
  } | null;
}

export function useWorkbenchSummary() {
  return useQuery({
    queryKey: ["conversations", "workbench-summary"],
    queryFn: () => apiFetch<WorkbenchSummaryDto>("/api/v1/conversations/workbench-summary"),
    staleTime: 10_000,
    retry: 1,
  });
}

export function useConversationDiagnostics(conversationId: string) {
  return useQuery({
    queryKey: ["conversation", conversationId, "diagnostics"],
    queryFn: () =>
      apiFetch<ConversationDiagnosticsDto>(`/api/v1/conversations/${conversationId}/diagnostics`),
    staleTime: 5_000,
    retry: 1,
  });
}
