import { useState, type FormEvent } from "react";
import { channelLabel } from "../../entities/conversation/channel";
import {
  FIELD_LABELS,
  useOrderAction,
  useOrderRequest,
  useOrderRequests,
  useUpdateOrderRequest,
  type OrderRequest,
} from "../../entities/order/api";
import { validateOrderPatch, type OrderEditFormValues } from "../../entities/order/form";
import { ApiError } from "../../shared/api/client";
import { useI18n } from "../../shared/i18n";
import { OrderFlowTab } from "./OrderFlowTab";

const VND = new Intl.NumberFormat("vi-VN");

function EditForm({ detail, onDone }: { detail: OrderRequest; onDone: () => void }) {
  const patch = useUpdateOrderRequest();
  const firstItem = detail.items[0];
  const [values, setValues] = useState<OrderEditFormValues>({
    quantity: firstItem?.quantity ? String(firstItem.quantity) : "",
    variant: firstItem?.variant ?? "",
    name: detail.customer.name ?? "",
    phone: detail.customer.phone ?? "",
    address: detail.customer.address ?? "",
    delivery_time: detail.customer.delivery_time ?? "",
    note: detail.customer.note ?? "",
  });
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
    patch.mutate({ id: detail.id, ...res.value }, { onSuccess: onDone });
  };

  return (
    <form className="stack" onSubmit={submit} aria-label="Sửa phiếu đặt hàng">
      {detail.items.length > 0 && (
        <div className="row">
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
        </div>
      )}
      <label>
        Tên người nhận
        <input value={values.name} maxLength={100} onChange={(e) => set("name", e.target.value)} />
      </label>
      <label>
        Số điện thoại
        <input value={values.phone} maxLength={20} placeholder="09xxxxxxxx" onChange={(e) => set("phone", e.target.value)} />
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
      {formError && (
        <p className="error" role="alert">
          {formError}
        </p>
      )}
      {patch.isError && (
        <p className="error" role="alert">
          {patch.error instanceof ApiError && patch.error.status === 409
            ? "Phiếu này vừa được người khác xử lý."
            : "Không lưu được thay đổi. Kiểm tra lại thông tin."}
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

/** Chi tiết một phiếu: số điện thoại đầy đủ và tồn kho hiện tại (có thể đã hết sau khi ghi phiếu). */
function Detail({ id, editing, onDoneEdit }: { id: string; editing: boolean; onDoneEdit: () => void }) {
  const q = useOrderRequest(id);
  if (!q.data) return <p className="state">Đang tải…</p>;
  if (editing) return <EditForm detail={q.data} onDone={onDoneEdit} />;
  const c = q.data.customer;
  return (
    <dl className="stack">
      {Object.entries(c).map(([k, v]) => (
        <div key={k}>
          <dt>
            {FIELD_LABELS[k] ?? k}
            {q.data.unverified.includes(k) && <small className="muted"> (bot ghi, chưa xác minh)</small>}
          </dt>
          <dd>{v}</dd>
        </div>
      ))}
      {q.data.items.map((i) =>
        i.stock_now === 0 ? (
          <p key={i.sku} className="error" role="alert">
            {i.name} {i.variant} hiện đã hết hàng.
          </p>
        ) : null,
      )}
    </dl>
  );
}

function Card({ o, open, onToggle }: { o: OrderRequest; open: boolean; onToggle: () => void }) {
  const act = useOrderAction();
  const [editing, setEditing] = useState(false);
  const startEdit = () => {
    if (!open) onToggle();
    setEditing(true);
  };
  return (
    <article className="card" aria-label={`Phiếu đặt hàng của ${o.customer_name ?? "khách"}`}>
      <div className="row">
        <strong>{o.customer_name ?? "Khách"}</strong>
        <span className={`badge ${o.status === "ready" ? "handoff_suggested" : "ok"}`}>
          {o.status !== "ready"
            ? "Bot đang hỏi thêm"
            : o.destination === "staff_confirms"
              ? "Đủ thông tin, chờ xác nhận"
              : "Đã gửi link, khách tự đặt"}
        </span>
        <span className={`channel-badge channel-${o.channel}`}>{channelLabel(o.channel)}</span>
      </div>
      <ul className="plain">
        {o.items.map((i) => (
          <li key={i.sku}>
            {i.name} {i.variant ?? ""} × {i.quantity || "?"} · {VND.format(i.unit_price_vnd)} đ
          </li>
        ))}
      </ul>
      <p>
        Tạm tính {VND.format(o.subtotal_vnd)} đ <small className="muted">(chưa gồm phí ship)</small>
        {o.customer.phone && <> · SĐT {o.customer.phone}</>}
      </p>
      {o.missing.length > 0 && (
        <p className="muted">Còn thiếu: {o.missing.map((f) => FIELD_LABELS[f] ?? f).join(", ")}</p>
      )}
      {open && <Detail id={o.id} editing={editing} onDoneEdit={() => setEditing(false)} />}
      {act.isError && (
        <p className="error" role="alert">
          {act.error instanceof ApiError && act.error.status === 409
            ? "Phiếu này vừa được người khác xử lý."
            : "Không thực hiện được. Thử lại sau."}
        </p>
      )}
      <div className="row">
        <button
          type="button"
          className="link"
          onClick={() => {
            if (open) setEditing(false);
            onToggle();
          }}
        >
          {open ? "Ẩn chi tiết" : "Xem chi tiết"}
        </button>
        {!editing && (
          <button type="button" className="link" onClick={startEdit}>
            Sửa
          </button>
        )}
        <button type="button" disabled={act.isPending} onClick={() => act.mutate({ id: o.id, action: "confirm" })}>
          Xác nhận
        </button>
        <button type="button" className="link" disabled={act.isPending} onClick={() => act.mutate({ id: o.id, action: "cancel" })}>
          Hủy
        </button>
      </div>
    </article>
  );
}

/** "Đơn chờ xác nhận" & cấu hình quy trình đặt hàng (thiết kế 03 §4–§5). */
export function OrdersPage({ canManage = false }: { canManage?: boolean }) {
  const { t } = useI18n();
  const [tab, setTab] = useState<"requests" | "flow">("requests");
  const list = useOrderRequests();
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="admin-page">
      <h1>{t.orders.title}</h1>
      <div role="tablist" className="tabs">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "requests"}
          className={tab === "requests" ? "active" : ""}
          onClick={() => setTab("requests")}
        >
          {t.orders.tabRequests}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "flow"}
          className={tab === "flow" ? "active" : ""}
          onClick={() => setTab("flow")}
        >
          {t.orders.tabFlow}
        </button>
      </div>
      <div role="tabpanel">
        {tab === "flow" ? (
          <OrderFlowTab canManage={canManage} />
        ) : (
          <>
            {list.isPending && <p className="state">{t.common.loading}</p>}
            {list.isError && (
              <p className="error" role="alert">
                {t.orders.loadError}
              </p>
            )}
            {list.data && list.data.items.length === 0 && <p className="muted">{t.orders.empty}</p>}
            <ul className="plain stack">
              {list.data?.items.map((o) => (
                <li key={o.id}>
                  <Card o={o} open={open === o.id} onToggle={() => setOpen(open === o.id ? null : o.id)} />
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}
