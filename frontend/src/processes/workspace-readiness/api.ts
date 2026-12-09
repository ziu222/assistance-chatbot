import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import type { View } from "../../app/AppShell";
import { apiFetch } from "../../shared/api/client";
import { formatBusinessError } from "../../shared/domain";

export type OperationalState =
  | "draft_setup"
  | "sandbox_shadow"
  | "supervised_hybrid"
  | "autopilot_active"
  | "emergency_paused";

export type BlockerCode =
  | "no_active_channel"
  | "knowledge_empty"
  | "no_agent_configured"
  | "tenant_kill_switch_off"
  | "daily_budget_exhausted"
  | "agent_mode_manual"
  | "agent_mode_shadow";

export type ChecklistItemId = "channel" | "knowledge" | "policy" | "agent" | "budget";

export interface WorkspaceReadinessDto {
  operational_state: OperationalState;
  active_blocker: {
    code: BlockerCode;
    target_view: View;
    can_quick_fix: boolean;
  } | null;
  checklist: {
    id: ChecklistItemId;
    done: boolean;
    target_view: View;
    current_value: number;
    target_value: number;
  }[];
  completed_steps: number;
  total_steps: number;
  budget: {
    cap_micro: number;
    spent_micro: number;
    remaining_micro: number;
    utilization_pct: number;
    status: "unlimited" | "healthy" | "warning" | "exhausted";
    cap_usd: string;
    spent_usd: string;
  };
  metrics_today: {
    open_conversations: number;
    waiting_handoffs: number;
    pending_orders: number;
  };
  can_run_quick_setup: boolean;
}

export interface QuickSetupResponseDto {
  created_agent: boolean;
  promoted_to_shadow: boolean;
  published_policy: boolean;
  enabled_ai: boolean;
  readiness: WorkspaceReadinessDto;
}

export const READINESS_QUERY_KEY = ["workspace-readiness"] as const;

export function useWorkspaceReadiness() {
  return useQuery({
    queryKey: READINESS_QUERY_KEY,
    queryFn: () => apiFetch<WorkspaceReadinessDto>("/api/v1/workspace/readiness"),
    staleTime: 15_000,
    retry: 1,
  });
}

export function useQuickSetup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { agent_name?: string; daily_cap_usd?: number; enable_shadow?: boolean } = {}) =>
      apiFetch<QuickSetupResponseDto>("/api/v1/workspace/quick-setup", {
        method: "POST",
        body: {
          agent_name: body.agent_name ?? "Trợ lý Atlas",
          daily_cap_usd: body.daily_cap_usd ?? 5,
          enable_shadow: body.enable_shadow ?? true,
        },
      }),
    onSuccess: (data) => {
      qc.setQueryData(READINESS_QUERY_KEY, data.readiness);
      void qc.invalidateQueries({ queryKey: ["agents"] });
      void qc.invalidateQueries({ queryKey: ["ai-settings"] });
      void qc.invalidateQueries({ queryKey: ["policy"] });
      toast.success("Đã thiết lập & kích hoạt Trợ lý AI ở chế độ Chạy nháp an toàn!");
    },
    onError: (err) => {
      toast.error(formatBusinessError(err));
    },
  });
}
