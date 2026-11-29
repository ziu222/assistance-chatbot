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
  allowed_origins?: string[];
  public_config?: { greeting?: string; privacy_url?: string };
};

export type ChannelListResponse = {
  items: ChannelConnection[];
  credentials_configured: boolean;
  public_origin?: string;
};

export type CreateWebchatInput = {
  allowed_origins: string[];
  greeting?: string;
  privacy_url?: string;
};

export type CreateMessengerInput = {
  page_id: string;
  page_access_token: string;
  app_secret: string;
  verify_token: string;
};

export type UpdateChannelInput = {
  id: string;
  status?: ChannelStatus;
  page_access_token?: string;
  app_secret?: string;
  verify_token?: string;
  allowed_origins?: string[];
  greeting?: string;
  privacy_url?: string;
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

/** Tạo kết nối widget webchat mới với danh sách origin được phép nhúng. */
export function useCreateWebchatChannel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateWebchatInput) =>
      apiFetch<ChannelConnection>("/api/v1/channels/webchat", { method: "POST", body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: channelKeys.list });
      void qc.invalidateQueries({ queryKey: ["channel-connections"] });
    },
  });
}

/** Đổi trạng thái `active`/`disabled`, xoay vòng token/secret hoặc sửa cấu hình widget webchat. */
export function useUpdateChannel() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: UpdateChannelInput) => {
      const payload: Omit<UpdateChannelInput, "id"> = {};
      if (body.status !== undefined) payload.status = body.status;
      if (body.page_access_token !== undefined) payload.page_access_token = body.page_access_token;
      if (body.app_secret !== undefined) payload.app_secret = body.app_secret;
      if (body.verify_token !== undefined) payload.verify_token = body.verify_token;
      if (body.allowed_origins !== undefined) payload.allowed_origins = body.allowed_origins;
      if (body.greeting !== undefined) payload.greeting = body.greeting;
      if (body.privacy_url !== undefined) payload.privacy_url = body.privacy_url;
      return apiFetch<ChannelConnection>(`/api/v1/channels/${id}`, { method: "PATCH", body: payload });
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: channelKeys.list });
      void qc.invalidateQueries({ queryKey: ["channel-connections"] });
    },
  });
}
