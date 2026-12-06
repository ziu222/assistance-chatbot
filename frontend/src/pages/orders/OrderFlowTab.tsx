import { useState, type FormEvent } from "react";
import {
  ALL_ORDER_FIELDS,
  DESTINATION_LABELS,
  FIELD_LABELS,
  useApplyOrderFlowSuggestion,
  useOrderFlow,
  useOrderFlowLearningSuggestions,
  usePublishOrderFlow,
  useRestoreOrderFlow,
  useSuggestOrderFlow,
  type OrderDestination,
  type OrderField,
  type OrderFlowConfig,
  type PaymentMethod,
} from "../../entities/order/api";
import { validateOrderFlowConfig } from "../../entities/order/form";
import { SuggestPanel } from "../../features/suggest-writing/SuggestPanel";

const CHANNELS: { id: string; label: string }[] = [
  { id: "webchat", label: "Web" },
  { id: "messenger", label: "Messenger" },
  { id: "zalo_oa", label: "Zalo OA" },
];

const FILLED_LABELS: Partial<Record<keyof OrderFlowConfig, string>> = {
  payment_methods: "Hình thức thanh toán",
  payment_text: "Hướng dẫn thanh toán",
};

function FlowEditor({
  initial,
  currentNumber,
  canManage,
}: {
  initial: OrderFlowConfig;
  currentNumber: number | null;
  canManage: boolean;
}) {
  const [cfg, setCfg] = useState<OrderFlowConfig>(initial);
  const [formError, setFormError] = useState<string | null>(null);
  const publish = usePublishOrderFlow();
  const suggest = useSuggestOrderFlow();
  const [filledNote, setFilledNote] = useState<string | null>(null);

  // Chỉ chép các trường máy đã điền vào bản nháp; phần chủ shop đang sửa dở giữ nguyên.
  const prefill = () => {
    suggest.mutate(undefined, {
      onSuccess: ({ suggested, filled }) => {
        if (filled.length === 0) {
          setFilledNote("Chưa thấy thông tin thanh toán trong FAQ/Tài liệu đã duyệt.");
          return;
        }
        setCfg((prev) => ({ ...prev, ...Object.fromEntries(filled.map((f) => [f, suggested[f]])) }));
        setFilledNote(
          `Đã điền: ${filled.map((f) => FILLED_LABELS[f] ?? f).join(", ")}. Kiểm tra lại rồi bấm "Phát hành phiên bản mới".`,
        );
      },
    });
  };

  const toggleField = (field: OrderField) => {
    setCfg((prev) => {
      const has = prev.required_fields.includes(field);
      const next = has ? prev.required_fields.filter((f) => f !== field) : [...prev.required_fields, field];
      return { ...prev, required_fields: ALL_ORDER_FIELDS.filter((f) => next.includes(f)) };
    });
  };

  const togglePayment = (m: PaymentMethod) => {
    setCfg((prev) => {
      const has = prev.payment_methods.includes(m);
      const next = has ? prev.payment_methods.filter((x) => x !== m) : [...prev.payment_methods, m];
      return { ...prev, payment_methods: next };
    });
  };

  const setChannelDest = (provider: string, dest: string) => {
    setCfg((prev) => {
      const cur = prev.by_channel[provider] ?? {};
      return {
        ...prev,
        by_channel: {
          ...prev.by_channel,
          [provider]: { ...cur, destination: (dest || null) as OrderDestination | null },
        },
      };
    });
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const res = validateOrderFlowConfig(cfg);
    if (!res.ok) {
      setFormError(res.error);
      return;
    }
    setFormError(null);
    publish.mutate(res.value);
  };

  return (
    <form className="card stack" onSubmit={submit} aria-label="Cấu hình quy trình đặt hàng">
      <div className="row">
        <h3>
          Cấu hình quy trình đặt hàng{" "}
          {currentNumber !== null ? <span className="badge approved">Bản #{currentNumber}</span> : <span className="badge">Chưa phát hành</span>}
        </h3>
        {canManage && (
          <button type="button" className="secondary" disabled={suggest.isPending} onClick={prefill}>
            {suggest.isPending ? "Đang đọc FAQ/Tài liệu…" : "Điền sẵn từ FAQ/Tài liệu"}
          </button>
        )}
      </div>
      {filledNote && <p role="status">{filledNote}</p>}
      {suggest.isError && (
        <p className="error" role="alert">
          Không lấy được gợi ý. Thử lại sau.
        </p>
      )}
      <label className="row">
        <input
          type="checkbox"
          checked={cfg.enabled}
          disabled={!canManage}
          onChange={(e) => setCfg((prev) => ({ ...prev, enabled: e.target.checked }))}
        />
        <strong>Bật quy trình đặt hàng</strong>
      </label>
      <small className="muted">
        Khi bật, bot sẽ tra kho, báo giá theo catalog, thu thập đủ các trường cần thiết rồi tạo phiếu đặt hàng (không tự chốt đơn).
      </small>

      <fieldset className="stack" disabled={!canManage}>
        <legend>Trường bắt buộc (bot hỏi lần lượt theo thứ tự)</legend>
        <div className="row">
          {ALL_ORDER_FIELDS.map((f) => (
            <label key={f} className="row">
              <input type="checkbox" checked={cfg.required_fields.includes(f)} onChange={() => toggleField(f)} />
              {FIELD_LABELS[f] ?? f}
            </label>
          ))}
        </div>
      </fieldset>

      <label>
        Cách hướng khách khi đủ thông tin
        <select
          value={cfg.destination}
          disabled={!canManage}
          onChange={(e) => setCfg((prev) => ({ ...prev, destination: e.target.value as OrderDestination }))}
        >
          {(Object.entries(DESTINATION_LABELS) as [OrderDestination, string][]).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>

      {cfg.destination === "website_checkout" && (
        <label>
          Link trang thanh toán website (HTTPS)
          <input
            type="url"
            placeholder="https://shop.vn/checkout"
            disabled={!canManage}
            value={cfg.checkout_url ?? ""}
            onChange={(e) => setCfg((prev) => ({ ...prev, checkout_url: e.target.value }))}
          />
        </label>
      )}

      <fieldset className="stack" disabled={!canManage}>
        <legend>Hình thức thanh toán</legend>
        <div className="row">
          <label className="row">
            <input type="checkbox" checked={cfg.payment_methods.includes("cod")} onChange={() => togglePayment("cod")} />
            Thanh toán khi nhận hàng (COD)
          </label>
          <label className="row">
            <input
              type="checkbox"
              checked={cfg.payment_methods.includes("bank_transfer")}
              onChange={() => togglePayment("bank_transfer")}
            />
            Chuyển khoản ngân hàng
          </label>
        </div>
      </fieldset>

      <label>
        Hướng dẫn thanh toán (dùng nguyên văn, tùy chọn)
        <textarea
          rows={3}
          maxLength={1000}
          disabled={!canManage}
          placeholder="Vd: Shop nhận COD toàn quốc hoặc chuyển khoản trước."
          value={cfg.payment_text ?? ""}
          onChange={(e) => setCfg((prev) => ({ ...prev, payment_text: e.target.value }))}
        />
      </label>
      {canManage && (
        <SuggestPanel
          text={cfg.payment_text ?? ""}
          kind="policy"
          onUse={(text) => setCfg((prev) => ({ ...prev, payment_text: text }))}
        />
      )}

      <label>
        Câu xác nhận ghi nhận yêu cầu (dùng nguyên văn)
        <textarea
          rows={2}
          maxLength={500}
          required
          disabled={!canManage}
          value={cfg.confirm_text}
          onChange={(e) => setCfg((prev) => ({ ...prev, confirm_text: e.target.value }))}
        />
      </label>
      {canManage && (
        <SuggestPanel
          text={cfg.confirm_text}
          kind="policy"
          onUse={(text) => setCfg((prev) => ({ ...prev, confirm_text: text }))}
        />
      )}

      <fieldset className="stack" disabled={!canManage}>
        <legend>Ghi đè cách hướng khách theo từng kênh (tùy chọn)</legend>
        {CHANNELS.map((ch) => (
          <label key={ch.id} className="row">
            <span>{ch.label}:</span>
            <select
              value={cfg.by_channel[ch.id]?.destination ?? ""}
              onChange={(e) => setChannelDest(ch.id, e.target.value)}
            >
              <option value="">Dùng mặc định ở trên</option>
              {(Object.entries(DESTINATION_LABELS) as [OrderDestination, string][]).map(([id, label]) => (
                <option key={id} value={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        ))}
      </fieldset>

      {formError && (
        <p className="error" role="alert">
          {formError}
        </p>
      )}
      {publish.isError && (
        <p className="error" role="alert">
          Không phát hành được cấu hình. Kiểm tra lại dữ liệu.
        </p>
      )}
      {publish.isSuccess && <p role="status">Đã phát hành bản quy trình mới.</p>}
      {canManage && (
        <div className="row">
          <button type="submit" disabled={publish.isPending}>
            {publish.isPending ? "Đang phát hành…" : "Phát hành phiên bản mới"}
          </button>
        </div>
      )}
    </form>
  );
}

function LearningSuggestionsCard({ canManage }: { canManage: boolean }) {
  const query = useOrderFlowLearningSuggestions(7);
  const apply = useApplyOrderFlowSuggestion();
  const [appliedMsg, setAppliedMsg] = useState<string | null>(null);

  if (query.isPending || query.isError || !query.data) return null;
  const { window_days, confirmed_count, min_samples, suggestions } = query.data;

  return (
    <section className="card stack" aria-label="Gợi ý học quy trình đặt hàng">
      <div className="row">
        <h3>Gợi ý học từ đơn đã xác nhận ({window_days} ngày qua)</h3>
        <span className="badge">{confirmed_count} đơn</span>
      </div>
      {appliedMsg && <p role="status">{appliedMsg}</p>}
      {apply.isError && (
        <p className="error" role="alert">
          Không áp dụng được gợi ý. Thử lại sau.
        </p>
      )}
      {confirmed_count < min_samples ? (
        <p className="muted">
          Cần ít nhất {min_samples} đơn xác nhận trong {window_days} ngày gần nhất để hệ thống đề xuất
          cải tiến quy trình.
        </p>
      ) : suggestions.length === 0 ? (
        <p className="muted">
          Quy trình hiện tại đang khớp tốt với {confirmed_count} đơn gần đây, chưa có đề xuất thay đổi.
        </p>
      ) : (
        <ul className="plain stack">
          {suggestions.map((s) => (
            <li key={`${s.action}-${s.field}`} className="row">
              <span>
                {s.message}{" "}
                <span className="badge">{Math.round(s.ratio * 100)}%</span>
              </span>
              {canManage && (
                <button
                  type="button"
                  disabled={apply.isPending}
                  onClick={() => {
                    setAppliedMsg(null);
                    apply.mutate(
                      { action: s.action, field: s.field },
                      {
                        onSuccess: (next) => {
                          setAppliedMsg(
                            `Đã cập nhật quy trình (${s.action === "add_field" ? "thêm" : "bỏ"} ${s.label}) và phát hành Bản #${next.current}.`,
                          );
                        },
                      },
                    );
                  }}
                >
                  {apply.isPending ? "Đang áp dụng…" : "Áp dụng & Phát hành"}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function OrderFlowTab({ canManage }: { canManage: boolean }) {
  const flow = useOrderFlow();
  const restore = useRestoreOrderFlow();

  if (flow.isPending) return <p className="state">Đang tải…</p>;
  if (flow.isError || !flow.data) {
    return (
      <p className="error" role="alert">
        Không tải được cấu hình quy trình đặt hàng.
      </p>
    );
  }

  const { current, config, releases } = flow.data;

  return (
    <div className="stack">
      {!canManage && <p className="muted">Bạn chỉ có quyền xem cấu hình quy trình đặt hàng.</p>}
      <LearningSuggestionsCard canManage={canManage} />
      <FlowEditor key={current ?? "draft"} initial={config} currentNumber={current} canManage={canManage} />
      <section className="card stack" aria-label="Lịch sử phiên bản quy trình đặt hàng">
        <h3>Lịch sử phát hành</h3>
        {releases.length === 0 && <p className="muted">Chưa có phiên bản nào được phát hành.</p>}
        <ul className="plain">
          {releases.map((r) => {
            const isCurrent = r.number === current;
            return (
              <li key={r.number} className="row">
                <strong>Bản #{r.number}</strong>
                {isCurrent && <span className="badge approved">Đang dùng</span>}
                <small className="muted">{new Date(r.created_at).toLocaleString("vi-VN")}</small>
                {canManage && !isCurrent && (
                  <button
                    type="button"
                    className="link"
                    disabled={restore.isPending}
                    onClick={() => restore.mutate(r.number)}
                  >
                    Khôi phục bản này
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
