import { useState, type FormEvent } from "react";
import {
  FIELD_LABELS,
  useConversationOrder,
  useOrderAction,
  useOrderRequest,
  useUpdateOrderRequest,
  type OrderRequest,
} from "../../entities/order/api";
import {
  orderRequestToEditValues,
  validateOrderPatch,
  type OrderEditFormValues,
} from "../../entities/order/form";
import { ApiError } from "../../shared/api/client";
import { formatBusinessError, formatMinorCurrency } from "../../shared/domain";

const CONFLICT_MESSAGE = "Phiếu này vừa được người khác xử lý.";

function QuickEditForm({
  detail,
  onDone,
  onConflict,
}: {
  detail: OrderRequest;
  onDone: () => void;
  onConflict: () => void;
}) {
  const patch = useUpdateOrderRequest();
  const [values, setValues] = useState<OrderEditFormValues>(() => orderRequestToEditValues(detail));
  const [formError, setFormError] = useState<string | null>(null);

  const set = (k: keyof OrderEditFormValues, v: string) => setValues((prev) => ({ ...prev, [k]: v }));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const res = validateOrderPatch(values, detail.items.length > 0);
    if (!res.ok) {
      setFormError(res.error);
      return;
    }
    setFormError(null);
    patch.mutate(
      { id: detail.id, ...res.value, expected_version: detail.version },
      {
        onSuccess: onDone,
        onError: (err) => {
          if (err instanceof ApiError && err.status === 409) onConflict();
        },
      },
    );
  };

  return (
    <form className="order-banner-edit" onSubmit={submit} aria-label="Sửa nhanh phiếu đặt hàng">
      {detail.items.map((i) =>
        i.stock_now === 0 ? (
          <p key={i.sku} className="error" role="alert">
            {i.name} {i.variant ?? ""} hiện đã hết hàng.
          </p>
        ) : null,
      )}
      <div className="order-banner-grid">
        {detail.items.length > 0 && (
          <>
            <label>
              Size/màu
              <input
                value={values.variant}
                maxLength={100}
                placeholder="vd: Size M / Đen"
                onChange={(e) => set("variant", e.target.value)}
              />
            </label>
            <label>
              Số lượng
              <input
                type="number"
                min={1}
                max={999}
                value={values.quantity}
                onChange={(e) => set("quantity", e.target.value)}
              />
            </label>
          </>
        )}
        <label>
          Tên người nhận
          <input value={values.name} maxLength={100} onChange={(e) => set("name", e.target.value)} />
        </label>
        <label>
          Số điện thoại
          <input
            value={values.phone}
            maxLength={20}
            placeholder="09xxxxxxxx"
            onChange={(e) => set("phone", e.target.value)}
          />
        </label>
        <label>
          Địa chỉ nhận hàng
          <input value={values.address} maxLength={300} onChange={(e) => set("address", e.target.value)} />
        </label>
        <label>
          Giờ nhận hàng
          <input value={values.delivery_time} maxLength={100} onChange={(e) => set("delivery_time", e.target.value)} />
        </label>
        <label>
          Ghi chú
          <input value={values.note} maxLength={300} onChange={(e) => set("note", e.target.value)} />
        </label>
      </div>
      {formError && (
        <p className="error" role="alert">
          {formError}
        </p>
      )}
      {patch.isError && !(patch.error instanceof ApiError && patch.error.status === 409) && (
        <p className="error" role="alert">
          Không lưu được thay đổi. Kiểm tra lại thông tin.
        </p>
      )}
      <div className="row">
        <button type="submit" disabled={patch.isPending}>
          {patch.isPending ? "Đang lưu…" : "Lưu phiếu"}
        </button>
        <button type="button" className="link" onClick={onDone}>
          Hủy sửa
        </button>
      </div>
    </form>
  );
}

function QuickEditLoader({
  id,
  onDone,
  onConflict,
}: {
  id: string;
  onDone: () => void;
  onConflict: () => void;
}) {
  const detail = useOrderRequest(id);
  if (detail.isPending) return <p className="muted">Đang tải chi tiết phiếu…</p>;
  if (detail.isError || !detail.data) {
    return (
      <p className="error" role="alert">
        Không tải được chi tiết phiếu đặt hàng.
      </p>
    );
  }
  return <QuickEditForm key={detail.data.id} detail={detail.data} onDone={onDone} onConflict={onConflict} />;
}

export function ConversationOrderBanner({ conversationId }: { conversationId: string }) {
  const orderQuery = useConversationOrder(conversationId);
  const act = useOrderAction();
  const [editing, setEditing] = useState(false);
  const [conflictMsg, setConflictMsg] = useState<string | null>(null);

  const order = orderQuery.data ?? null;

  if (!order) {
    if (!conflictMsg) return null;
    return (
      <div className="order-banner conflict" role="alert">
        <div className="order-banner-head">
          <span className="error">{conflictMsg}</span>
          <button type="button" className="link" onClick={() => setConflictMsg(null)}>
            Đóng
          </button>
        </div>
      </div>
    );
  }

  const presentFields = Object.entries(order.customer).filter(([, value]) => Boolean(value));
  const currency = order.currency ?? "VND";
  const isMarketplace = order.destination === "marketplace_link";

  const runAction = (action: "confirm" | "cancel" | "redirect") => {
    setConflictMsg(null);
    act.mutate(
      {
        id: order.id,
        action,
        expected_version: order.version,
        ...(action === "redirect"
          ? { external_url: order.external_url ?? order.items.find((it) => it.url)?.url ?? undefined }
          : {}),
      },
      {
        onSuccess: () => setEditing(false),
        onError: (err) => {
          if (err instanceof ApiError && err.status === 409) {
            setEditing(false);
            setConflictMsg(CONFLICT_MESSAGE);
          }
        },
      },
    );
  };

  return (
    <section className={`order-banner ${order.status}`} aria-label="Phiếu đặt hàng đang mở">
      <div className="order-banner-head">
        <span className={`badge ${order.status === "ready" ? "handoff_suggested" : "ok"}`}>
          {order.status !== "ready"
            ? "Bot đang hỏi thêm"
            : order.destination === "staff_confirms"
              ? "Đủ thông tin, chờ xác nhận"
              : "Đã gửi link, khách tự đặt"}
        </span>
        <span className="order-banner-summary">
          {order.items.length > 0
            ? order.items
                .map((i) => `${i.name}${i.variant ? ` ${i.variant}` : ""} × ${i.quantity || "?"}`)
                .join(", ")
            : "Chưa chọn món"}
          {" · "}
          <strong>Tạm tính {formatMinorCurrency(order.subtotal_vnd, currency)}</strong>{" "}
          <small className="muted">(chưa gồm phí ship)</small>
        </span>
        <div className="order-banner-actions">
          <button
            type="button"
            className="order-confirm-btn"
            disabled={act.isPending}
            onClick={() => runAction(isMarketplace ? "redirect" : "confirm")}
          >
            {isMarketplace ? "Đẩy sang sàn" : "Xác nhận"}
          </button>
          <button
            type="button"
            className="link"
            onClick={() => {
              setConflictMsg(null);
              setEditing((prev) => !prev);
            }}
          >
            {editing ? "Đóng sửa" : "Sửa nhanh"}
          </button>
          <button
            type="button"
            className="link"
            disabled={act.isPending}
            onClick={() => runAction("cancel")}
          >
            Hủy
          </button>
        </div>
      </div>

      {(presentFields.length > 0 || order.missing.length > 0) && (
        <div className="order-banner-meta">
          {presentFields.length > 0 && (
            <span>
              Đã có:{" "}
              {presentFields
                .map(([k, v]) => `${FIELD_LABELS[k] ?? k}: ${v}${order.unverified.includes(k) ? " (chưa xác minh)" : ""}`)
                .join(" · ")}
            </span>
          )}
          {order.missing.length > 0 && (
            <span className="muted">
              Còn thiếu: {order.missing.map((f) => FIELD_LABELS[f] ?? f).join(", ")}
            </span>
          )}
        </div>
      )}

      {conflictMsg && (
        <p className="error order-banner-error" role="alert">
          {conflictMsg}
        </p>
      )}
      {act.isError && !(act.error instanceof ApiError && act.error.status === 409) && (
        <p className="error order-banner-error" role="alert">
          {formatBusinessError(act.error)}
        </p>
      )}

      {editing && (
        <QuickEditLoader
          id={order.id}
          onDone={() => setEditing(false)}
          onConflict={() => {
            setEditing(false);
            setConflictMsg(CONFLICT_MESSAGE);
          }}
        />
      )}
    </section>
  );
}
