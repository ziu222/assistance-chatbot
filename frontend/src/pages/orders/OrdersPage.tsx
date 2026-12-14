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
import { formatBusinessError, formatMinorCurrency } from "../../shared/domain";
import { useI18n } from "../../shared/i18n";
import { OrderFlowTab } from "./OrderFlowTab";

const AUDIT_LABELS: Record<string, string> = {
  edited: "Chỉnh sửa phiếu",
  confirmed: "Xác nhận đơn",
  redirected_external: "Chuyển hướng ra sàn / link ngoài",
  cancelled: "Hủy phiếu",
};

const STATUS_BADGE: Record<OrderRequest["status"], { label: string; cls: string }> = {
  collecting: { label: "Bot đang hỏi thêm", cls: "ok" },
  ready: { label: "Đủ thông tin, chờ xử lý", cls: "handoff_suggested" },
  confirmed: { label: "Đã xác nhận", cls: "ok" },
  redirected_external: { label: "Đã đẩy sang sàn / link", cls: "ok" },
  cancelled: { label: "Đã hủy", cls: "muted" },
  expired: { label: "Hết hạn", cls: "muted" },
};

type OrderFilter = "open" | "confirmed" | "redirected_external" | "closed";

const FILTER_STATUSES: Record<OrderFilter, OrderRequest["status"][]> = {
  open: ["ready", "collecting"],
  confirmed: ["confirmed"],
  redirected_external: ["redirected_external"],
  closed: ["cancelled", "expired"],
};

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
    patch.mutate(
      { id: detail.id, ...res.value, expected_version: detail.version },
      { onSuccess: onDone },
    );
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
        <input
          value={values.delivery_time}
          maxLength={100}
          onChange={(e) => set("delivery_time", e.target.value)}
        />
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
          {formatBusinessError(patch.error)}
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

/** Chi tiết phiếu: SĐT đầy đủ, tồn kho & độ tươi catalog hiện tại, snapshot giá & nhật ký thao tác. */
function Detail({ id, editing, onDoneEdit }: { id: string; editing: boolean; onDoneEdit: () => void }) {
  const q = useOrderRequest(id);
  if (!q.data) return <p className="state">Đang tải…</p>;
  if (editing) return <EditForm detail={q.data} onDone={onDoneEdit} />;
  const c = q.data.customer;
  const currency = q.data.currency ?? "VND";
  return (
    <div className="stack">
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
      </dl>
      {q.data.items.map((i) => (
        <div key={`${i.sku}-${i.variant ?? ""}`}>
          {i.stock_now === 0 && (
            <p className="error" role="alert">
              {i.name} {i.variant ?? ""} hiện đã hết hàng.
            </p>
          )}
          {i.stale && (
            <p className="muted" role="status">
              Lưu ý: Sản phẩm {i.name} từ nguồn <code>{i.catalog_source ?? "ngoài"}</code> đã quá hạn
              đồng bộ hoặc ngừng bán.
            </p>
          )}
        </div>
      ))}
      {q.data.price_snapshot && (
        <p className="muted">
          Snapshot khóa giá: <strong>{formatMinorCurrency(q.data.price_snapshot.subtotal_minor, q.data.price_snapshot.currency || currency)}</strong>
          {" · "}nguồn{" "}
          <code>
            {q.data.price_snapshot.items.map((it) => it.catalog_source ?? "catalog").join(", ") || "catalog"}
          </code>
          {q.data.external_url && (
            <>
              {" · "}
              <a href={q.data.external_url} target="_blank" rel="noreferrer">
                Link sàn/checkout
              </a>
            </>
          )}
        </p>
      )}
      {q.data.audit_events && q.data.audit_events.length > 0 && (
        <div className="stack">
          <strong className="muted">Nhật ký xử lý</strong>
          <ul className="plain">
            {q.data.audit_events.map((ev) => (
              <li key={ev.id} className="muted">
                {AUDIT_LABELS[ev.action] ?? ev.action} ({ev.from_status} → {ev.to_status}) ·{" "}
                {new Date(ev.created_at).toLocaleString("vi-VN")}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Card({ o, open, onToggle }: { o: OrderRequest; open: boolean; onToggle: () => void }) {
  const act = useOrderAction();
  const [editing, setEditing] = useState(false);
  const currency = o.currency ?? "VND";
  const isOpen = o.status === "collecting" || o.status === "ready";
  const isMarketplace = o.destination === "marketplace_link";
  const badge =
    o.status === "ready" && o.destination !== "staff_confirms"
      ? { label: "Đã gửi link, khách tự đặt", cls: "handoff_suggested" }
      : STATUS_BADGE[o.status];

  const startEdit = () => {
    if (!open) onToggle();
    setEditing(true);
  };

  const primaryAction = () => {
    if (isMarketplace) {
      act.mutate({
        id: o.id,
        action: "redirect",
        expected_version: o.version,
        external_url: o.external_url ?? o.items.find((it) => it.url)?.url ?? undefined,
      });
      return;
    }
    act.mutate({ id: o.id, action: "confirm", expected_version: o.version });
  };

  const needsStaleOverride =
    act.error instanceof ApiError && act.error.code === "catalog_item_stale_or_inactive";

  return (
    <article className="card" aria-label={`Phiếu đặt hàng của ${o.customer_name ?? "khách"}`}>
      <div className="row">
        <strong>{o.customer_name ?? "Khách"}</strong>
        <span className={`badge ${badge.cls}`}>{badge.label}</span>
        <span className={`channel-badge channel-${o.channel}`}>{channelLabel(o.channel)}</span>
      </div>
      <ul className="plain">
        {o.items.map((i) => (
          <li key={`${i.sku}-${i.variant ?? ""}`}>
            {i.name} {i.variant ?? ""} × {i.quantity || "?"} ·{" "}
            {formatMinorCurrency(i.unit_price_vnd, currency)}
          </li>
        ))}
      </ul>
      <p>
        Tạm tính {formatMinorCurrency(o.subtotal_vnd, currency)}{" "}
        <small className="muted">(chưa gồm phí ship)</small>
        {o.customer.phone && <> · SĐT {o.customer.phone}</>}
      </p>
      {o.missing.length > 0 && (
        <p className="muted">Còn thiếu: {o.missing.map((f) => FIELD_LABELS[f] ?? f).join(", ")}</p>
      )}
      {open && <Detail id={o.id} editing={editing} onDoneEdit={() => setEditing(false)} />}
      {act.isError && (
        <p className="error" role="alert">
          {formatBusinessError(act.error)}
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
        {isOpen && !editing && (
          <button type="button" className="link" onClick={startEdit}>
            Sửa
          </button>
        )}
        {isOpen && (
          <>
            <button type="button" disabled={act.isPending} onClick={primaryAction}>
              {isMarketplace ? "Đẩy sang sàn" : "Xác nhận"}
            </button>
            {needsStaleOverride && (
              <button
                type="button"
                className="link"
                disabled={act.isPending}
                onClick={() =>
                  act.mutate({
                    id: o.id,
                    action: "confirm",
                    expected_version: o.version,
                    allow_stale: true,
                  })
                }
              >
                Vẫn xác nhận (bỏ qua giá cũ)
              </button>
            )}
            <button
              type="button"
              className="link"
              disabled={act.isPending}
              onClick={() => act.mutate({ id: o.id, action: "cancel", expected_version: o.version })}
            >
              Hủy
            </button>
          </>
        )}
      </div>
    </article>
  );
}

/** "Đơn chờ xác nhận" & cấu hình quy trình đặt hàng (thiết kế 03 §4–§5 & Phase B4 OMS Lite). */
export function OrdersPage({ canManage = false }: { canManage?: boolean }) {
  const { t } = useI18n();
  const [tab, setTab] = useState<"requests" | "flow">("requests");
  const [filter, setFilter] = useState<OrderFilter>("open");
  const list = useOrderRequests(FILTER_STATUSES[filter]);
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
            <div className="row" role="group" aria-label="Lọc trạng thái đơn">
              {(
                [
                  ["open", "Chờ xử lý"],
                  ["confirmed", "Đã xác nhận"],
                  ["redirected_external", "Chuyển sang sàn"],
                  ["closed", "Đã hủy / Hết hạn"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={filter === key ? "active" : "link"}
                  onClick={() => {
                    setOpen(null);
                    setFilter(key);
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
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
