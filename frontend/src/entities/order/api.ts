import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";
import { pickOpenOrderRequest } from "./form";

export type OrderItem = {
  catalog_item_id?: string | null;
  sku: string;
  name: string;
  variant: string | null;
  quantity: number;
  unit_price_vnd: number;
  url?: string | null;
  stock_now?: number | null;
  catalog_source?: string | null;
  external_id?: string | null;
  catalog_synced_at?: string | null;
  stale?: boolean;
};
export type OrderPriceSnapshot = {
  currency: string;
  subtotal_minor: number;
  frozen_at: string;
  payment_method: string | null;
  destination: string;
  external_url: string | null;
  has_stale_item: boolean;
  items: Array<{
    sku: string;
    name: string;
    variant: string | null;
    quantity: number;
    unit_price_minor: number;
    catalog_source: string | null;
    external_id: string | null;
    catalog_synced_at: string | null;
    stale_at_confirm: boolean;
  }>;
};
export type OrderAuditEvent = {
  id: string;
  actor_id: string | null;
  action: "edited" | "confirmed" | "redirected_external" | "cancelled";
  from_status: string;
  to_status: string;
  payload: Record<string, unknown>;
  created_at: string;
};
export type OrderRequest = {
  id: string;
  conversation_id: string;
  status: "collecting" | "ready" | "confirmed" | "redirected_external" | "cancelled" | "expired";
  version?: number;
  channel: string;
  destination: "staff_confirms" | "product_link" | "marketplace_link" | "website_checkout";
  currency?: string;
  payment_method?: "cod" | "bank_transfer" | "external" | null;
  external_url?: string | null;
  price_snapshot?: OrderPriceSnapshot | null;
  customer_name: string | null;
  items: OrderItem[];
  subtotal_vnd: number;
  customer: Partial<Record<"name" | "phone" | "address" | "delivery_time" | "note", string>>;
  unverified: string[];
  missing: string[];
  opened_at: string;
  closed_at?: string | null;
  audit_events?: OrderAuditEvent[];
};

export const FIELD_LABELS: Record<string, string> = {
  product: "sản phẩm",
  variant: "size/màu",
  quantity: "số lượng",
  name: "tên",
  phone: "SĐT",
  address: "địa chỉ",
  delivery_time: "giờ nhận",
  note: "ghi chú",
};

export const ALL_ORDER_FIELDS = [
  "product",
  "variant",
  "quantity",
  "name",
  "phone",
  "address",
  "delivery_time",
  "note",
] as const;
export type OrderField = (typeof ALL_ORDER_FIELDS)[number];
export type OrderDestination = "staff_confirms" | "product_link" | "marketplace_link" | "website_checkout";
export type PaymentMethod = "cod" | "bank_transfer";

export const DESTINATION_LABELS: Record<OrderDestination, string> = {
  staff_confirms: "Nhân viên gọi/nhắn xác nhận",
  product_link: "Gửi link trang sản phẩm từ catalog",
  marketplace_link: "Gửi link sản phẩm trên sàn",
  website_checkout: "Gửi link thanh toán website",
};

export type ChannelOverride = {
  destination?: OrderDestination | null;
  required_fields?: OrderField[] | null;
};

export type OrderFlowConfig = {
  enabled: boolean;
  required_fields: OrderField[];
  payment_methods: PaymentMethod[];
  payment_text: string | null;
  destination: OrderDestination;
  confirm_text: string;
  by_channel: Record<string, ChannelOverride>;
  checkout_url: string | null;
};

export type OrderFlowRelease = {
  number: number;
  created_at: string;
  current?: boolean;
};

export type OrderFlowState = {
  current: number | null;
  config: OrderFlowConfig;
  releases: OrderFlowRelease[];
};

const flowKey = ["order-flow"] as const;
const learningSuggestionsKey = ["order-flow-learning-suggestions"] as const;

export const useOrderFlow = () =>
  useQuery({
    queryKey: flowKey,
    queryFn: () => apiFetch<OrderFlowState>("/api/v1/order-flow"),
  });

export function usePublishOrderFlow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (config: OrderFlowConfig) =>
      apiFetch<OrderFlowState>("/api/v1/order-flow/releases", { method: "POST", body: config }),
    onSuccess: (data) => {
      qc.setQueryData(flowKey, data);
      void qc.invalidateQueries({ queryKey: learningSuggestionsKey });
    },
  });
}

export type OrderFlowSuggestion = {
  suggested: OrderFlowConfig;
  filled: (keyof OrderFlowConfig)[];
  sources: { type: "faq" | "doc"; id: string }[];
};

/** Bản nháp điền sẵn từ FAQ/tài liệu đã duyệt. Không phát hành, không đổi cache cấu hình. */
export function useSuggestOrderFlow() {
  return useMutation({
    mutationFn: () => apiFetch<OrderFlowSuggestion>("/api/v1/order-flow/suggest", { method: "POST" }),
  });
}

export function useRestoreOrderFlow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (number: number) =>
      apiFetch<OrderFlowState>(`/api/v1/order-flow/releases/${number}/restore`, { method: "POST" }),
    onSuccess: (data) => {
      qc.setQueryData(flowKey, data);
      void qc.invalidateQueries({ queryKey: learningSuggestionsKey });
    },
  });
}

export type OrderFlowLearningAction = "add_field" | "remove_field";

export type OrderFlowLearningSuggestion = {
  action: OrderFlowLearningAction;
  field: OrderField;
  label: string;
  count: number;
  total: number;
  ratio: number;
  message: string;
};

export type OrderFlowLearningSuggestionsResponse = {
  window_days: number;
  confirmed_count: number;
  min_samples: number;
  suggestions: OrderFlowLearningSuggestion[];
};

export const useOrderFlowLearningSuggestions = (days = 7) =>
  useQuery({
    queryKey: [...learningSuggestionsKey, days] as const,
    queryFn: () =>
      apiFetch<OrderFlowLearningSuggestionsResponse>(
        `/api/v1/order-flow/learning-suggestions?days=${encodeURIComponent(days)}`,
      ),
  });

export function useApplyOrderFlowSuggestion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { action: OrderFlowLearningAction; field: OrderField }) =>
      apiFetch<OrderFlowState>("/api/v1/order-flow/learning-suggestions/apply", {
        method: "POST",
        body,
      }),
    onSuccess: (data) => {
      qc.setQueryData(flowKey, data);
      void qc.invalidateQueries({ queryKey: learningSuggestionsKey });
    },
  });
}

const key = ["order-requests"] as const;

export const useOrderRequests = (statuses?: OrderRequest["status"][]) =>
  useQuery({
    queryKey: statuses ? ([...key, "list", ...statuses] as const) : key,
    queryFn: () => {
      const qs = statuses?.length
        ? `?${statuses.map((s) => `status=${encodeURIComponent(s)}`).join("&")}`
        : "";
      return apiFetch<{ items: OrderRequest[] }>(`/api/v1/order-requests${qs}`);
    },
  });

/**
 * Phiếu đặt hàng đang mở (`collecting` / `ready`) của một hội thoại.
 * Dùng chung tiền tố `["order-requests"]` để tín hiệu SSE `order_request.updated`
 * và các mutation xác nhận/sửa/hủy tự động làm mới.
 */
export const useConversationOrder = (conversationId: string) =>
  useQuery({
    queryKey: [...key, "conversation", conversationId] as const,
    queryFn: () =>
      apiFetch<{ items: OrderRequest[] }>(
        `/api/v1/order-requests?conversation_id=${encodeURIComponent(conversationId)}`,
      ),
    select: (res) => pickOpenOrderRequest(res.items),
  });

/** Chi tiết (số điện thoại đầy đủ, tồn kho hiện tại); chỉ tải khi nhân viên mở phiếu. */
export const useOrderRequest = (id: string | null) =>
  useQuery({
    queryKey: [...key, id],
    queryFn: () => apiFetch<OrderRequest>(`/api/v1/order-requests/${id}`),
    enabled: id !== null,
  });

export type CustomerFieldKey = "name" | "phone" | "address" | "delivery_time" | "note";
export type CustomerPatch = Partial<Record<CustomerFieldKey, string | null>>;
export type OrderPatchInput = {
  id: string;
  customer?: CustomerPatch;
  quantity?: number;
  variant?: string | null;
  expected_version?: number;
};

export function useUpdateOrderRequest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: OrderPatchInput) =>
      apiFetch<OrderRequest>(`/api/v1/order-requests/${id}`, { method: "PATCH", body }),
    onSettled: (_, __, vars) => {
      void qc.invalidateQueries({ queryKey: key });
      void qc.invalidateQueries({ queryKey: [...key, vars.id] });
      void qc.invalidateQueries({ queryKey: ["handoffs"] });
    },
  });
}

export type OrderActionInput = {
  id: string;
  action: "confirm" | "cancel" | "redirect";
  expected_version?: number;
  payment_method?: "cod" | "bank_transfer";
  external_url?: string;
  allow_stale?: boolean;
};

export function useOrderAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, ...body }: OrderActionInput) =>
      apiFetch<{ ok: boolean; order?: OrderRequest }>(`/api/v1/order-requests/${id}/${action}`, {
        method: "POST",
        body: Object.keys(body).length > 0 ? body : undefined,
      }),
    onSettled: (_, __, vars) => {
      void qc.invalidateQueries({ queryKey: key });
      void qc.invalidateQueries({ queryKey: [...key, vars.id] });
      void qc.invalidateQueries({ queryKey: ["handoffs"] });
    },
  });
}
