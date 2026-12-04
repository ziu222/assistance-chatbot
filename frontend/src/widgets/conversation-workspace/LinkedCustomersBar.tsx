import { useState, type FormEvent } from "react";
import {
  useConversationList,
  useLinkCustomer,
  useLinkedConversations,
  useUnlinkCustomer,
} from "../../entities/conversation/api";
import { channelLabel } from "../../entities/conversation/channel";
import { linkableCustomers } from "../../entities/conversation/links";
import { ApiError } from "../../shared/api/client";

export function LinkedCustomersBar({
  customerId,
  onSelectConversation,
}: {
  customerId: string;
  onSelectConversation?: (conversationId: string) => void;
}) {
  const linked = useLinkedConversations(customerId);
  const allConvs = useConversationList(null, null);
  const linkMut = useLinkCustomer(customerId);
  const unlinkMut = useUnlinkCustomer(customerId);
  const [showForm, setShowForm] = useState(false);
  const [selectedOtherId, setSelectedOtherId] = useState("");
  const [note, setNote] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const linkedCustomers = linked.data?.linked_customers ?? [];
  const linkedConversations = linked.data?.conversations ?? [];
  const options = linkableCustomers(
    allConvs.conversations,
    customerId,
    linkedCustomers.map((c) => c.customer_id),
  );

  const handleLink = (e: FormEvent) => {
    e.preventDefault();
    const targetId = selectedOtherId.trim();
    if (!targetId) return;
    setErrorMsg(null);
    linkMut.mutate(
      { other_customer_id: targetId, note: note.trim() || null },
      {
        onSuccess: () => {
          setSelectedOtherId("");
          setNote("");
          setShowForm(false);
        },
        onError: (err) => {
          if (err instanceof ApiError && err.status === 422) {
            setErrorMsg("Không thể nối một khách hàng với chính mình.");
          } else if (err instanceof ApiError && err.status === 404) {
            setErrorMsg("Không tìm thấy khách hàng cần nối.");
          } else {
            setErrorMsg("Không nối được khách hàng. Thử lại sau.");
          }
        },
      },
    );
  };

  return (
    <section className="linked-bar" aria-label="Khách hàng liên kết chéo kênh">
      <div className="linked-bar-head">
        <strong>
          Khách liên kết{linkedCustomers.length > 0 ? ` (${linkedCustomers.length})` : ""}
        </strong>
        {linkedCustomers.length === 0 && !showForm && (
          <span className="muted">Chưa liên kết kênh khác</span>
        )}
        <button
          type="button"
          className="link"
          onClick={() => {
            setShowForm((v) => !v);
            setErrorMsg(null);
          }}
        >
          {showForm ? "Đóng" : "Nối khách"}
        </button>
      </div>

      {linkedCustomers.length > 0 && (
        <ul className="plain linked-list">
          {linkedCustomers.map((lc) => {
            const convs = linkedConversations.filter((c) => c.customer.id === lc.customer_id);
            return (
              <li key={lc.customer_id} className="linked-item">
                <div className="row">
                  <span>{lc.display_name}</span>
                  {lc.note && <span className="muted">· {lc.note}</span>}
                  <button
                    type="button"
                    className="link"
                    disabled={unlinkMut.isPending}
                    onClick={() => unlinkMut.mutate(lc.customer_id)}
                  >
                    Gỡ liên kết
                  </button>
                </div>
                {convs.length > 0 && (
                  <div className="linked-convs">
                    {convs.map((conv) => (
                      <button
                        key={conv.id}
                        type="button"
                        className="linked-conv-chip"
                        onClick={() => onSelectConversation?.(conv.id)}
                      >
                        <span className={`channel-badge channel-${conv.connection.provider}`}>
                          {channelLabel(conv.connection.provider)}
                        </span>
                        <span className="linked-conv-preview">
                          {conv.last_message_preview || "Xem hội thoại"}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {showForm && (
        <form className="linked-form" onSubmit={handleLink} aria-label="Nối khách hàng khác kênh">
          <div className="row">
            <select
              aria-label="Chọn khách hàng cần nối"
              value={selectedOtherId}
              onChange={(e) => setSelectedOtherId(e.target.value)}
            >
              <option value="">-- Chọn khách trong Hộp thư --</option>
              {options.map((opt) => (
                <option key={opt.customerId} value={opt.customerId}>
                  {opt.displayName} ({channelLabel(opt.provider)})
                </option>
              ))}
            </select>
            <input
              aria-label="Ghi chú liên kết"
              value={note}
              maxLength={200}
              placeholder="Ghi chú (vd: cùng SĐT)"
              onChange={(e) => setNote(e.target.value)}
            />
            <button type="submit" disabled={!selectedOtherId || linkMut.isPending}>
              {linkMut.isPending ? "Đang nối…" : "Xác nhận nối"}
            </button>
          </div>
          {errorMsg && (
            <p className="error" role="alert">
              {errorMsg}
            </p>
          )}
        </form>
      )}
    </section>
  );
}
