import { createContext, useContext, useMemo, type ReactNode } from "react";
import { enMessages } from "./messages/en";
import { jaMessages } from "./messages/ja";
import { viMessages, type TranslationSchema } from "./messages/vi";

export type UiLocale = "vi" | "en" | "ja";

export const UI_LOCALES: readonly { code: UiLocale; label: string }[] = [
  { code: "vi", label: "VI" },
  { code: "en", label: "EN" },
  { code: "ja", label: "JA" },
];

const MESSAGES: Record<UiLocale, TranslationSchema> = {
  vi: viMessages,
  en: enMessages,
  ja: jaMessages,
};

export function normalizeUiLocale(raw: string | null | undefined): UiLocale {
  if (!raw) return "vi";
  const sub = raw.trim().toLowerCase().replace("_", "-").split("-")[0];
  if (sub === "en" || sub === "ja" || sub === "vi") return sub;
  return "vi";
}

export function formatLocaleBadge(locale: string | null | undefined): string | null {
  if (!locale) return null;
  const sub = locale.trim().replace("_", "-").split("-")[0];
  return sub ? sub.toUpperCase() : null;
}

type I18nContextValue = {
  locale: UiLocale;
  t: TranslationSchema;
};

const I18nContext = createContext<I18nContextValue>({
  locale: "vi",
  t: viMessages,
});

export function I18nProvider({ locale, children }: { locale: UiLocale; children: ReactNode }) {
  const value = useMemo<I18nContextValue>(
    () => ({ locale, t: MESSAGES[locale] ?? viMessages }),
    [locale],
  );
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}

export { MESSAGES, type TranslationSchema };
