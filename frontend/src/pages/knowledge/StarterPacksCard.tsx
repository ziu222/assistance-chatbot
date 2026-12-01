import { useState, type FormEvent } from "react";
import {
  useApplyStarterPack,
  useStarterPacks,
  type ApplyPackResult,
  type StarterPack,
} from "../../entities/knowledge/api";
import { previewPackFaq } from "../../entities/knowledge/packs";
import { topicLabel } from "../../entities/knowledge/topics";

function PackConfigurator({
  pack,
  onApplied,
}: {
  pack: StarterPack;
  onApplied: (res: ApplyPackResult) => void;
}) {
  const apply = useApplyStarterPack();
  const [values, setValues] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<Set<string>>(() => new Set(pack.faqs.map((f) => f.key)));

  const toggleKey = (key: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const previews = pack.faqs.map((faq) => previewPackFaq(faq, values));
  const selectedKeys = pack.faqs.map((f) => f.key).filter((k) => selected.has(k));

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (selectedKeys.length === 0) return;
    apply.mutate(
      { packId: pack.id, values, selected_keys: selectedKeys },
      { onSuccess: onApplied },
    );
  };

  return (
    <form className="stack" onSubmit={submit}>
      <p className="muted">{pack.description}</p>
      <div className="grid">
        {pack.placeholders.map((p) => (
          <label key={p.key}>
            {p.label}
            <input
              value={values[p.key] ?? ""}
              maxLength={500}
              placeholder={p.example}
              onChange={(e) => setValues((prev) => ({ ...prev, [p.key]: e.target.value }))}
            />
          </label>
        ))}
      </div>
      <div className="row">
        <strong>
          Chọn câu hỏi muốn tạo bản nháp ({selectedKeys.length}/{pack.faqs.length})
        </strong>
        <button
          type="button"
          className="link"
          onClick={() => setSelected(new Set(pack.faqs.map((f) => f.key)))}
        >
          Chọn tất cả
        </button>
        <button type="button" className="link" onClick={() => setSelected(new Set())}>
          Bỏ chọn hết
        </button>
      </div>
      <ul className="plain stack">
        {previews.map((item) => {
          const checked = selected.has(item.key);
          return (
            <li key={item.key} className="suggestion">
              <label className="row">
                <input type="checkbox" checked={checked} onChange={() => toggleKey(item.key)} />
                <strong>{item.question}</strong>
                {item.topics.map((t) => (
                  <span key={t} className="badge">
                    {topicLabel(t)}
                  </span>
                ))}
              </label>
              <p className="pre">{item.answer}</p>
              {checked && item.unfilled.length > 0 && (
                <small className="muted">
                  Chưa điền: {item.unfilled.join(", ")} (vẫn tạo bản nháp được, cần điền trước khi duyệt)
                </small>
              )}
            </li>
          );
        })}
      </ul>
      {apply.isError && (
        <p className="error" role="alert">
          Không áp dụng được gói kiến thức mẫu. Thử lại sau.
        </p>
      )}
      <div className="row">
        <button type="submit" disabled={apply.isPending || selectedKeys.length === 0}>
          {apply.isPending ? "Đang tạo bản nháp…" : `Tạo bản nháp (${selectedKeys.length} câu)`}
        </button>
      </div>
    </form>
  );
}

export function StarterPacksCard({
  canManage,
  onApplied,
}: {
  canManage: boolean;
  onApplied: () => void;
}) {
  const packsQuery = useStarterPacks();
  const [open, setOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  if (!canManage) return null;

  const packs = packsQuery.data?.items ?? [];
  const activePack = packs.find((p) => p.id === selectedId) ?? packs[0] ?? null;

  return (
    <section className="card" aria-label="Gói kiến thức soạn sẵn theo ngành hàng">
      <div className="row">
        <h3>Gói kiến thức mẫu theo ngành hàng</h3>
        <button type="button" className="link" onClick={() => setOpen((v) => !v)}>
          {open ? "Thu gọn" : "Chọn gói mẫu"}
        </button>
      </div>
      <p className="muted">
        Tạo nhanh bộ câu hỏi bản nháp theo ngành hàng (không tự phát hành). Bạn có thể bỏ câu không phù hợp, điền số
        liệu thật rồi duyệt trong tab FAQ.
      </p>
      {notice && <p className="channel-notice ok">{notice}</p>}
      {open && (
        <div className="stack">
          {packsQuery.isPending && <p className="state">Đang tải gói mẫu…</p>}
          {packsQuery.isError && (
            <p className="error" role="alert">
              Không tải được danh sách gói kiến thức mẫu.
            </p>
          )}
          {packs.length > 0 && (
            <div className="row" role="group" aria-label="Chọn ngành hàng">
              {packs.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  className={activePack?.id === p.id ? "" : "secondary"}
                  onClick={() => {
                    setSelectedId(p.id);
                    setNotice(null);
                  }}
                >
                  {p.name}
                </button>
              ))}
            </div>
          )}
          {activePack && (
            <PackConfigurator
              key={activePack.id}
              pack={activePack}
              onApplied={(res) => {
                setNotice(
                  `Đã tạo ${res.created.length} bản nháp vào tab FAQ${
                    res.skipped > 0 ? ` (bỏ qua ${res.skipped} câu đã có)` : ""
                  }. Hãy kiểm tra, điền đủ biến giữ chỗ rồi bấm Duyệt.`,
                );
                setOpen(false);
                onApplied();
              }}
            />
          )}
        </div>
      )}
    </section>
  );
}
