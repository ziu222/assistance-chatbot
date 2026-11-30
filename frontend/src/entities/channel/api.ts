import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";
import type { ChannelProvider } from "../conversation/channel";

export type ChannelStatus = "active" | "disabled";

export type ChannelConnection = {
  id: string;
  provider: ChannelProvider;
  external_account_id: string | null;
  status: ChannelStatus;
  public_key: string | null;
  has_credentials: boolean;
  webhook_url: string | null;
  created_at: string;
};

export type ChannelListResponse = {
  items: ChannelConnection[];
  credentials_configured: boolean;
};

export type CreateMessengerInput = {
  page_id: string;
  page_access_token: string;
  app_secret: string;
  verify_token: string;
};

export type CreateZaloInput = {
  oa_id: string;
  app_id: string;
  oa_secret_key: string;
  access_token: string;
  refresh_token: string;
};

export type UpdateChannelInput = {
  id: string;
  status?: ChannelStatus;
  page_access_token?: string;
  app_secret?: string;
  verify_token?: string;
  app_id?: string;
  oa_secret_key?: string;
  access_token?: string;
  refresh_token?: string;
};

export const channelKeys = {
  list: ["channels"] as const,
};

/** Lấy danh sách kết nối kênh của cửa hàng (chỉ `owner`/`admin` có quyền gọi). */
export const useChannels = (enabled = true) =>
  useQuery({
    queryKey: channelKeys.list,
    queryFn: () => apiFetch<ChannelListResponse>("/api/v1/channels"),
    enabled,
  });

/** Tạo kết nối Facebook Messenger mới với credentials được mã hóa phía server. */
export function useCreateMessengerChannel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateMessengerInput) =>
      apiFetch<ChannelConnection>("/api/v1/channels/messenger", { method: "POST", body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: channelKeys.list });
      void qc.invalidateQueries({ queryKey: ["channel-connections"] });
    },
  });
}

/** Tạo kết nối Zalo OA mới với credentials được mã hóa phía server. */
export function useCreateZaloChannel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateZaloInput) =>
      apiFetch<ChannelConnection>("/api/v1/channels/zalo", { method: "POST", body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: channelKeys.list });
      void qc.invalidateQueries({ queryKey: ["channel-connections"] });
    },
  });
}

/** Đổi trạng thái `active`/`disabled` hoặc xoay vòng token/secret; chỉ gửi các trường thay đổi. */
export function useUpdateChannel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: UpdateChannelInput) => {
      const payload: Omit<UpdateChannelInput, "id"> = {};
      if (body.status !== undefined) payload.status = body.status;
      if (body.page_access_token !== undefined) payload.page_access_token = body.page_access_token;
      if (body.app_secret !== undefined) payload.app_secret = body.app_secret;
      if (body.verify_token !== undefined) payload.verify_token = body.verify_token;
      if (body.app_id !== undefined) payload.app_id = body.app_id;
      if (body.oa_secret_key !== undefined) payload.oa_secret_key = body.oa_secret_key;
      if (body.access_token !== undefined) payload.access_token = body.access_token;
      if (body.refresh_token !== undefined) payload.refresh_token = body.refresh_token;
      return apiFetch<ChannelConnection>(`/api/v1/channels/${id}`, { method: "PATCH", body: payload });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: channelKeys.list });
      void qc.invalidateQueries({ queryKey: ["channel-connections"] });
    },
  });
}
