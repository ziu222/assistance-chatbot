import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";
import type { ChannelProvider } from "./channel";
import { flattenPages, type Conversation, type ConversationPage } from "./list";

export type ConversationStatusFilter = "open" | "closed" | null;
export type ConversationQueueFilter = "needs_attention" | "pending_orders" | "ai_handling" | null;

export const conversationKeys = {
  all: ["conversations"] as const,
  list: (
    provider?: ChannelProvider | null,
    status?: ConversationStatusFilter,
    queue?: ConversationQueueFilter,
  ) => ["conversations", provider ?? "all", status ?? "all", queue ?? "all"] as const,
  detail: (id: string) => ["conversation", id] as const,
};

export function useConversationList(
  provider?: ChannelProvider | null,
  status: ConversationStatusFilter = "open",
  queue: ConversationQueueFilter = null,
) {
  const query = useInfiniteQuery({
    queryKey: conversationKeys.list(provider, status, queue),
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: "30" });
      if (provider) params.set("provider", provider);
      if (status) params.set("status", status);
      if (queue) params.set("queue", queue);
      if (pageParam) params.set("cursor", pageParam);
      return apiFetch<ConversationPage>(`/api/v1/conversations?${params.toString()}`);
    },
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
  });
  return { ...query, conversations: query.data ? flattenPages(query.data.pages) : [] };
}

export function useConversation(id: string) {
  return useQuery({
    queryKey: conversationKeys.detail(id),
    queryFn: () => apiFetch<Conversation>(`/api/v1/conversations/${id}`),
  });
}

export function useCloseConversation(conversationId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Conversation>(`/api/v1/conversations/${conversationId}/close`, { method: "POST" }),
    onSuccess: (updated) => {
      qc.setQueryData(conversationKeys.detail(conversationId), updated);
      void qc.invalidateQueries({ queryKey: conversationKeys.all });
      void qc.invalidateQueries({ queryKey: ["handoffs"] });
    },
  });
}

export function useReopenConversation(conversationId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<Conversation>(`/api/v1/conversations/${conversationId}/reopen`, { method: "POST" }),
    onSuccess: (updated) => {
      qc.setQueryData(conversationKeys.detail(conversationId), updated);
      void qc.invalidateQueries({ queryKey: conversationKeys.all });
    },
  });
}

export function useUpdateConversationLocale(conversationId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (locale: string | null) =>
      apiFetch<Conversation>(`/api/v1/conversations/${conversationId}/locale`, {
        method: "PATCH",
        body: { locale },
      }),
    onSuccess: (updated) => {
      qc.setQueryData(conversationKeys.detail(conversationId), updated);
      void qc.invalidateQueries({ queryKey: conversationKeys.all });
    },
  });
}

export type ErasureResult = {
  customer_id: string;
  conversations_closed: number;
  messages_erased: number;
  orders_purged: number;
  links_removed: number;
};

export type LinkedCustomer = {
  customer_id: string;
  display_name: string;
  note: string | null;
  created_by: string | null;
  created_at: string;
};

export type LinkedConversationsResponse = {
  linked_customers: LinkedCustomer[];
  conversations: Conversation[];
};

export type CustomerLink = {
  customer_a_id: string;
  customer_b_id: string;
  note: string | null;
  created_by: string | null;
  created_at: string;
};

export const customerLinkKeys = {
  all: ["customer-links"] as const,
  forCustomer: (customerId: string) => ["customer-links", customerId] as const,
};

export function useLinkedConversations(customerId: string | undefined) {
  return useQuery({
    queryKey: customerLinkKeys.forCustomer(customerId ?? ""),
    queryFn: () =>
      apiFetch<LinkedConversationsResponse>(`/api/v1/customers/${customerId}/linked-conversations`),
    enabled: Boolean(customerId),
  });
}

export function useLinkCustomer(customerId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { other_customer_id: string; note?: string | null }) =>
      apiFetch<CustomerLink>(`/api/v1/customers/${customerId}/links`, {
        method: "POST",
        body,
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: customerLinkKeys.all });
    },
  });
}

export function useUnlinkCustomer(customerId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (otherCustomerId: string) =>
      apiFetch<void>(`/api/v1/customers/${customerId}/links/${otherCustomerId}`, {
        method: "DELETE",
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: customerLinkKeys.all });
    },
  });
}

export function useEraseCustomerPii() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (customerId: string) =>
      apiFetch<ErasureResult>(`/api/v1/customers/${customerId}/erase-pii`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: conversationKeys.all });
      void qc.invalidateQueries({ queryKey: ["conversation"] });
      // Xóa cache tin nhắn cũ ngay để không còn giữ PII trong bộ nhớ (useTimeline tải tăng dần).
      void qc.resetQueries({ queryKey: ["messages"] });
      void qc.invalidateQueries({ queryKey: ["handoffs"] });
      void qc.invalidateQueries({ queryKey: ["order-requests"] });
      void qc.invalidateQueries({ queryKey: customerLinkKeys.all });
    },
  });
}
