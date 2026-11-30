import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";
import type { ChannelProvider } from "./channel";
import { flattenPages, type Conversation, type ConversationPage } from "./list";

export type ConversationStatusFilter = "open" | "closed" | null;

export const conversationKeys = {
  all: ["conversations"] as const,
  list: (provider?: ChannelProvider | null, status?: ConversationStatusFilter) =>
    ["conversations", provider ?? "all", status ?? "all"] as const,
  detail: (id: string) => ["conversation", id] as const,
};

export function useConversationList(
  provider?: ChannelProvider | null,
  status: ConversationStatusFilter = "open",
) {
  const query = useInfiniteQuery({
    queryKey: conversationKeys.list(provider, status),
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: "30" });
      if (provider) params.set("provider", provider);
      if (status) params.set("status", status);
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

export type ErasureResult = {
  customer_id: string;
  conversations_closed: number;
  messages_erased: number;
  orders_purged: number;
};

export function useEraseCustomerPii() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (customerId: string) =>
      apiFetch<ErasureResult>(`/api/v1/customers/${customerId}/erase-pii`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: conversationKeys.all });
      void qc.invalidateQueries({ queryKey: ["conversation"] });
      void qc.invalidateQueries({ queryKey: ["messages"] });
      void qc.invalidateQueries({ queryKey: ["handoffs"] });
      void qc.invalidateQueries({ queryKey: ["order-requests"] });
    },
  });
}
