import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";

export type Kind = "faq" | "doc";
export type Entry = {
  id: string;
  status: "draft" | "approved" | "archived";
  topics: string[] | null;
  effective_topics: string[];
  updated_at: string;
} & ({ question: string; answer: string } | { title: string; body: string });
export type FaqEntry = Extract<Entry, { question: string }>;
export type DocEntry = Extract<Entry, { title: string }>;
export type Product = {
  id: string;
  sku: string;
  name: string;
  description?: string | null;
  price_vnd: number;
  variants: { size?: string; color?: string; stock?: number }[];
  source?: string;
  editable?: boolean;
  synced_at?: string | null;
};
export type Coverage = { topic: string; label: string; covered: boolean; sources: { type: Kind; id: string; title: string }[] };
export type Gap = { topic: string; label: string; count: number };
export type ImportResult = { items: number; created: number; updated: number };
export type SheetsSourceConfig = { spreadsheet_id: string; range: string };
export type MarketplaceProvider = "shopee" | "tiktok";
export type MarketplaceEnv = "sandbox" | "live";
export type MarketplaceAuthMode = "in_house" | "partner" | "aggregator";
export type MarketplaceSourceSummary = {
  source: MarketplaceProvider;
  env: MarketplaceEnv;
  auth_mode: MarketplaceAuthMode;
  shop_id: string | null;
  shop_cipher: string | null;
  has_credentials: boolean;
  health_error: string | null;
  updated_at: string | null;
};
export type CatalogSourceHealth = {
  source: string;
  status: "not_configured" | "healthy" | "stale" | "auth_expired" | "rate_limited" | "misconfigured";
  reason: string | null;
  last_synced_at: string | null;
  stale: boolean;
};
export type CatalogSyncRun = {
  id?: string;
  source: string;
  status: string;
  created?: number;
  updated?: number;
  deactivated?: number;
  errors?: string[];
  started_at: string;
  finished_at: string;
};
export type CatalogSourcesResponse = {
  service_account_email: string | null;
  credentials_configured?: boolean;
  sheets: SheetsSourceConfig | null;
  shopee?: MarketplaceSourceSummary | null;
  tiktok?: MarketplaceSourceSummary | null;
  health?: CatalogSourceHealth[];
  runs: CatalogSyncRun[];
};
export type MarketplaceSourceInput = {
  provider: MarketplaceProvider;
  env: MarketplaceEnv;
  auth_mode: MarketplaceAuthMode;
  shop_id: string;
  shop_cipher?: string | null;
  partner_id?: string;
  partner_key?: string;
  app_key?: string;
  app_secret?: string;
  access_token?: string;
  refresh_token?: string;
};
export type SheetsSyncResponse = {
  status: string;
  created: number;
  updated: number;
  deactivated: number;
  errors: string[];
};
export type KnowledgeRelease = {
  id: string;
  number: number;
  reason: "manual_edit" | "lesson";
  is_current: boolean;
  faq_count: number;
  doc_count: number;
  knowledge_hash: string;
  created_by: string | null;
  eval_run_id: string | null;
  created_at: string;
};
export type PackPlaceholder = { key: string; label: string; example: string };
export type PackFaq = { key: string; question: string; answer: string; topics: string[] };
export type StarterPack = {
  id: string;
  name: string;
  description: string;
  placeholders: PackPlaceholder[];
  faqs: PackFaq[];
};
export type ApplyPackInput = {
  packId: string;
  values: Record<string, string>;
  selected_keys?: string[];
};
export type ApplyPackResult = {
  pack_id: string;
  created: FaqEntry[];
  skipped: number;
};

const PATH: Record<Kind, string> = { faq: "/api/v1/knowledge/faqs", doc: "/api/v1/knowledge/docs" };
const key = (kind: Kind) => ["knowledge", kind] as const;

export const useEntries = <T extends Entry>(kind: Kind) =>
  useQuery({ queryKey: key(kind), queryFn: () => apiFetch<{ items: T[] }>(PATH[kind]) });

export function useCreateEntry(kind: Kind) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Record<string, unknown>) => apiFetch<Entry>(PATH[kind], { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge"] }), // độ phủ đổi theo
  });
}

export function useUpdateEntry(kind: Kind) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Record<string, unknown>) =>
      apiFetch<Entry>(`${PATH[kind]}/${id}`, { method: "PATCH", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge"] }), // độ phủ đổi theo
  });
}

export function useArchiveEntry(kind: Kind) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiFetch<void>(`${PATH[kind]}/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge"] }), // độ phủ đổi theo
  });
}

export function useImportCatalog() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (csv: string) => apiFetch<ImportResult>("/api/v1/catalog/import", { method: "POST", csv }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalog", "sources"] }),
  });
}

export const useCatalogSources = () =>
  useQuery({
    queryKey: ["catalog", "sources"],
    queryFn: () => apiFetch<CatalogSourcesResponse>("/api/v1/catalog/sources"),
  });

export function useSaveSheetsSource() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: SheetsSourceConfig) =>
      apiFetch<SheetsSourceConfig>("/api/v1/catalog/sources/sheets", { method: "PUT", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalog", "sources"] }),
  });
}

export function useSyncSheetsNow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<SheetsSyncResponse>("/api/v1/catalog/sources/sheets/sync", { method: "POST" }),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["catalog", "sources"] });
      void qc.invalidateQueries({ queryKey: ["catalog-search"] });
    },
  });
}

export function useSaveMarketplaceSource() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ provider, ...body }: MarketplaceSourceInput) =>
      apiFetch<MarketplaceSourceSummary>(`/api/v1/catalog/sources/${provider}`, {
        method: "PUT",
        body,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["catalog", "sources"] }),
  });
}

export function useSyncMarketplaceNow() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (provider: MarketplaceProvider) =>
      apiFetch<SheetsSyncResponse>(`/api/v1/catalog/sources/${provider}/sync`, { method: "POST" }),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["catalog", "sources"] });
      void qc.invalidateQueries({ queryKey: ["catalog-search"] });
    },
  });
}

/** Thử tìm như tool `search_products` của agent. Chỉ chạy khi có từ khóa. */
export const useCatalogSearch = (q: string) =>
  useQuery({
    queryKey: ["catalog-search", q],
    queryFn: () => apiFetch<{ items: Product[] }>(`/api/v1/catalog/search?q=${encodeURIComponent(q)}`),
    enabled: q.trim().length > 0,
  });

export const useProduct = (id: string | null) =>
  useQuery({
    queryKey: ["catalog-item", id],
    queryFn: () => apiFetch<Product>(`/api/v1/catalog/items/${id}`),
    enabled: id !== null,
  });

/** Chủ đề nào shop đã viết (FAQ/tài liệu đã duyệt), chủ đề nào chưa (§13.3). */
export const useCoverage = () =>
  useQuery({
    queryKey: ["knowledge", "coverage"],
    queryFn: () => apiFetch<{ items: Coverage[] }>("/api/v1/knowledge/coverage"),
  });

/** Số lần bot phải nhờ nhân viên vì thiếu nguồn, theo chủ đề. */
export const useGaps = (days = 7) =>
  useQuery({
    queryKey: ["knowledge", "gaps", days],
    queryFn: () => apiFetch<{ days: number; items: Gap[] }>(`/api/v1/knowledge/gaps?days=${days}`),
  });

/** Lịch sử bản phát hành tri thức có phiên bản (thiết kế 05 L2). */
export const useKnowledgeReleases = () =>
  useQuery({
    queryKey: ["knowledge", "releases"],
    queryFn: () => apiFetch<{ items: KnowledgeRelease[] }>("/api/v1/knowledge/releases"),
  });

export function useRestoreKnowledgeRelease() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (number: number) =>
      apiFetch<KnowledgeRelease>(`/api/v1/knowledge/releases/${number}/restore`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge"] }),
  });
}

/** Danh sách gói kiến thức mẫu theo ngành hàng (Copy-on-Apply). */
export const useStarterPacks = () =>
  useQuery({
    queryKey: ["knowledge", "packs"],
    queryFn: () => apiFetch<{ items: StarterPack[] }>("/api/v1/knowledge/packs"),
  });

/** Áp dụng gói mẫu vào danh sách FAQ dưới dạng bản nháp (`draft`), không tự phát hành. */
export function useApplyStarterPack() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ packId, values, selected_keys }: ApplyPackInput) =>
      apiFetch<ApplyPackResult>(`/api/v1/knowledge/packs/${encodeURIComponent(packId)}/apply`, {
        method: "POST",
        body: selected_keys ? { values, selected_keys } : { values },
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge"] }),
  });
}
