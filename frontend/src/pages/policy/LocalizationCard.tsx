import { useState } from "react";
import {
  useAvailableLocales,
  useTenantLocalization,
  useUpdateTenantLocalization,
} from "../../entities/localization/api";
import { ApiError } from "../../shared/api/client";

function toggleItem(list: string[], code: string): string[] {
  return list.includes(code) ? list.filter((c) => c !== code) : [...list, code];
}

export function LocalizationCard({ canManage }: { canManage: boolean }) {
  const available = useAvailableLocales();
  const tenantLoc = useTenantLocalization();
  const save = useUpdateTenantLocalization();

  const [draft, setDraft] = useState<{
    default_locale: string;
    supported_locales: string[];
    autopilot_locales: string[];
    currency: string;
  } | null>(null);

  if (tenantLoc.isError || available.isError) {
    return (
      <section className="card" aria-labelledby="loc-heading">
        <h2 id="loc-heading">Ngôn ngữ &amp; tiền tệ của shop</h2>
        <p className="error" role="alert">
          Không tải được cấu hình bản địa hóa.
        </p>
      </section>
    );
  }
  if (!tenantLoc.data || !available.data) {
    return (
      <section className="card" aria-labelledby="loc-heading">
        <h2 id="loc-heading">Ngôn ngữ &amp; tiền tệ của shop</h2>
        <p className="state">Đang tải…</p>
      </section>
    );
  }

  const current = draft ?? tenantLoc.data;
  const locales = available.data.locales;
  const currencies = available.data.currencies;

  const onToggleSupported = (code: string) => {
    const nextSupported = toggleItem(current.supported_locales, code);
    if (nextSupported.length === 0) return;
    const nextDefault = nextSupported.includes(current.default_locale)
      ? current.default_locale
      : nextSupported[0];
    const nextAutopilot = current.autopilot_locales.filter((c) => nextSupported.includes(c));
    setDraft({
      ...current,
      supported_locales: nextSupported,
      default_locale: nextDefault,
      autopilot_locales: nextAutopilot,
    });
  };

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    save.mutate(
      {
        default_locale: current.default_locale,
        supported_locales: current.supported_locales,
        autopilot_locales: current.autopilot_locales,
        currency: current.currency,
      },
      { onSuccess: () => setDraft(null) },
    );
  };

  return (
    <section className="card" aria-labelledby="loc-heading">
      <h2 id="loc-heading">Ngôn ngữ &amp; tiền tệ của shop</h2>
      <form onSubmit={onSubmit} className="stack">
        <div className="row">
          <label htmlFor="loc-default">Ngôn ngữ mặc định</label>
          <select
            id="loc-default"
            value={current.default_locale}
            disabled={!canManage || save.isPending}
            onChange={(e) => setDraft({ ...current, default_locale: e.target.value })}
          >
            {locales
              .filter((l) => current.supported_locales.includes(l.code))
              .map((l) => (
                <option key={l.code} value={l.code}>
                  {l.native_name} ({l.code})
                </option>
              ))}
          </select>

          <label htmlFor="loc-currency">Tiền tệ niêm yết</label>
          <select
            id="loc-currency"
            value={current.currency}
            disabled={!canManage || save.isPending}
            onChange={(e) => setDraft({ ...current, currency: e.target.value })}
          >
            {currencies.map((c) => (
              <option key={c.code} value={c.code}>
                {c.code} ({c.symbol})
              </option>
            ))}
          </select>
        </div>

        <fieldset>
          <legend>Ngôn ngữ hỗ trợ</legend>
          <div className="row">
            {locales.map((l) => (
              <label key={l.code} className="row">
                <input
                  type="checkbox"
                  checked={current.supported_locales.includes(l.code)}
                  disabled={!canManage || save.isPending}
                  onChange={() => onToggleSupported(l.code)}
                />
                {l.native_name} ({l.code})
              </label>
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend>Ngôn ngữ bật Autopilot (chỉ chủ shop)</legend>
          <div className="row">
            {locales
              .filter((l) => current.supported_locales.includes(l.code))
              .map((l) => (
                <label key={l.code} className="row">
                  <input
                    type="checkbox"
                    checked={current.autopilot_locales.includes(l.code)}
                    disabled={!canManage || !l.autopilot_capable || save.isPending}
                    onChange={() =>
                      setDraft({
                        ...current,
                        autopilot_locales: toggleItem(current.autopilot_locales, l.code),
                      })
                    }
                  />
                  {l.native_name} ({l.code})
                </label>
              ))}
          </div>
        </fieldset>

        {canManage && (
          <div className="row">
            <button type="submit" disabled={save.isPending || draft === null}>
              {save.isPending ? "Đang lưu…" : "Lưu bản địa hóa"}
            </button>
            {save.isSuccess && (
              <span className="muted" role="status">
                Đã lưu.
              </span>
            )}
            {save.isError && (
              <span className="error" role="alert">
                {save.error instanceof ApiError && save.error.status === 403
                  ? "Chỉ chủ shop mới được đổi ngôn ngữ Autopilot."
                  : "Không lưu được cấu hình."}
              </span>
            )}
          </div>
        )}
      </form>
    </section>
  );
}
