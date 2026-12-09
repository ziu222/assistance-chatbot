import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../shared/api/client";

export type LocaleInfo = {
  code: string;
  name: string;
  native_name: string;
  script: string;
  autopilot_capable: boolean;
};

export type CurrencyInfo = {
  code: string;
  decimals: number;
  symbol: string;
};

export type AvailableLocalesResponse = {
  locales: LocaleInfo[];
  currencies: CurrencyInfo[];
};

export type TenantLocalization = {
  default_locale: string;
  supported_locales: string[];
  autopilot_locales: string[];
  currency: string;
};

export const localizationKeys = {
  available: ["locales"] as const,
  tenant: ["tenant-localization"] as const,
};

export function useAvailableLocales() {
  return useQuery({
    queryKey: localizationKeys.available,
    queryFn: () => apiFetch<AvailableLocalesResponse>("/api/v1/locales"),
    staleTime: 10 * 60 * 1000,
  });
}

export function useTenantLocalization() {
  return useQuery({
    queryKey: localizationKeys.tenant,
    queryFn: () => apiFetch<TenantLocalization>("/api/v1/tenant/localization"),
  });
}

export function useUpdateTenantLocalization() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<TenantLocalization>) =>
      apiFetch<TenantLocalization>("/api/v1/tenant/localization", {
        method: "PATCH",
        body,
      }),
    onSuccess: (updated) => {
      qc.setQueryData(localizationKeys.tenant, updated);
    },
  });
}
