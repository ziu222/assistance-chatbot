import { useState } from "react";
import { useAgents, useAiSettings, useConnections, useUpdateAiSettings } from "../../entities/agent/api";
import {
  useAutopilotIntents,
  useAutopilotReplies,
  useDisableAutopilot,
  useEnableAutopilot,
  useLabelAutopilotReply,
  usePauseAutopilot,
  type AutopilotIntentItem,
} from "../../entities/autopilot/api";
import { LABELS, useCalibration, useComparisons, useLabel, useShadowSummary, type Label } from "../../entities/shadow/api";
import { ApiError } from "../../shared/api/client";
import { evaluateBudgetHealth, formatBusinessError, formatUsdFromMicro } from "../../shared/domain";
import { useI18n } from "../../shared/i18n";

const pct = (x: number | null) => (x === null ? "—" : `${Math.round(x * 100)}%`);

const MARKETPLACE_SET = new Set(["shopee", "tiktok", "pancake_shopee", "pancake_tiktok"]);

function TrustCenterOverview({
  isOwner,
  hasAutopilot,
  calibrated,
}: {
  isOwner: boolean;
  hasAutopilot: boolean;
  calibrated: boolean;
}) {
  const settings = useAiSettings();
  const updateSettings = useUpdateAiSettings();
  const agents = useAgents();
  const connections = useConnections();
  const [drawerOpen, setDrawerOpen] = useState(false);

  const ai = settings.data;
  const budget = evaluateBudgetHealth(ai?.daily_cost_cap_micro ?? 0, ai?.spent_today_micro ?? 0);
  const agentList = agents.data?.items ?? [];
  const connById = new Map((connections.data?.items ?? []).map((c) => [c.id, c]));
  const allowMkt = ai?.allow_marketplace_autopilot ?? false;

  const activeTier = hasAutopilot
    ? "autopilot"
    : agentList.some((a) => a.mode === "learning")
      ? "learning"
      : agentList.some((a) => a.mode === "shadow")
        ? "shadow"
        : "manual";

  return (
    <section className="card stack" aria-label="AI Trust Center">
      <div className="row">
        <strong>Thang tin cậy 4 cấp (AI Trust Center)</strong>
        <span className={`badge ${ai?.ai_enabled ? "approved" : "failed"}`}>
          {ai?.ai_enabled ? "AI đang bật" : "AI đang tắt"}
        </span>
        <span className={`badge ${budget.status === "exhausted" ? "failed" : "approved"}`}>
          FinOps hôm nay: {formatUsdFromMicro(budget.spentMicro)} /{" "}
          {budget.status === "unlimited" ? "Không giới hạn" : formatUsdFromMicro(budget.capMicro)} ({budget.utilizationPct}%)
        </span>
        <button type="button" className="link" onClick={() => setDrawerOpen((v) => !v)}>
          {drawerOpen ? "Ẩn Expert Governance Drawer" : "Mở Expert Governance Drawer"}
        </button>
      </div>

      <div className="row" role="list" aria-label="Trust Ladder">
        {(
          [
            { id: "manual", label: "1. Manual" },
            { id: "shadow", label: "2. Shadow" },
            { id: "learning", label: "3. Learning" },
            { id: "autopilot", label: "4. Autopilot" },
          ] as const
        ).map((step) => (
          <span key={step.id} className={`badge ${activeTier === step.id ? "approved" : ""}`}>
            {step.label}
          </span>
        ))}
      </div>

      {drawerOpen && (
        <div className="stack" style={{ borderTop: "1px solid var(--line)", paddingTop: "0.75rem" }}>
          <p className="muted">
            <strong>ChannelAutopilotCap &amp; Luật tuân thủ kênh sàn:</strong> Webchat / Messenger / Zalo OA cho phép tối đa{" "}
            <code>autopilot</code> khi đạt Readiness Gate ({calibrated ? "giám khảo đã hiệu chỉnh" : "đang hiệu chỉnh"}). Kênh
            sàn (Shopee / TikTok / Pancake) mặc định bị ghìm ở <code>learning</code> (<code>channel_capped_to_learning</code>) và
            luôn bật chặn link ngoài sàn (<code>disallowed_external_link</code>) + chống lặp nội dung 24h Shopee (
            <code>duplicate_reply_24h</code>).
          </p>

          <label className="row">
            <input
              type="checkbox"
              checked={allowMkt}
              disabled={!isOwner || updateSettings.isPending}
              onChange={(e) => updateSettings.mutate({ allow_marketplace_autopilot: e.target.checked })}
            />
            <span>
              Opt-in Autopilot cho kênh sàn khi có adapter chính thức (<code>allow_marketplace_autopilot</code> — chỉ Owner)
            </span>
          </label>
          {updateSettings.isError && (
            <p className="error" role="alert">
              {formatBusinessError(updateSettings.error)}
            </p>
          )}

          {agentList.length > 0 && (
            <ul className="plain">
              {agentList.map((a) => {
                const provider = connById.get(a.channel_connection_id)?.provider ?? "webchat";
                const isMarketplace = MARKETPLACE_SET.has(provider);
                const maxMode = isMarketplace && !allowMkt ? "learning (ghìm sàn)" : "autopilot (khi đủ gate)";
                return (
                  <li key={a.id} className="row">
                    <span>
                      <strong>{a.name}</strong> ({provider}) · mode hiện tại: <code>{a.mode}</code>
                    </span>
                    <span className={`badge ${isMarketplace && !allowMkt ? "failed" : "approved"}`}>
                      Trần kênh: {maxMode}
                    </span>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

/** Chủ shop gán nhãn cặp nháp ↔ câu nhân viên và bật/tắt tự trả lời theo ý định (thiết kế 04 & 06 A2). */
export function ShadowPage({ isOwner = false }: { isOwner?: boolean }) {
  const { t } = useI18n();
  const cal = useCalibration();
  const list = useComparisons();
  const label = useLabel();
  const sum = useShadowSummary(14);
  const ap = useAutopilotIntents(14);
  const apReplies = useAutopilotReplies(7);
  const labelReply = useLabelAutopilotReply();
  const enableAp = useEnableAutopilot();
  const disableAp = useDisableAutopilot();
  const pauseAp = usePauseAutopilot();
  const [apError, setApError] = useState<string | null>(null);
  const apByIntent = new Map<string, AutopilotIntentItem>(
    (ap.data?.items ?? []).map((x) => [x.intent, x]),
  );
  const hasAutopilot = (ap.data?.items ?? []).some((x) => x.state === "autopilot");
  const c = cal.data;
  return (
    <div className="admin-page">
      <div className="row">
        <h1>{t.shadow.title}</h1>
        {isOwner && (hasAutopilot || ap.data?.auto_send) && (
          <button
            type="button"
            disabled={pauseAp.isPending}
            onClick={() => {
              setApError(null);
              pauseAp.mutate(undefined, {
                onError: (e) => setApError(e instanceof ApiError ? e.message : "Không dừng được."),
              });
            }}
          >
            {t.shadow.pauseAll}
          </button>
        )}
      </div>
      <TrustCenterOverview
        isOwner={isOwner}
        hasAutopilot={hasAutopilot}
        calibrated={Boolean(c?.calibrated)}
      />
      {apError && (
        <p className="error" role="alert">
          {apError}
        </p>
      )}
      {ap.data && !ap.data.auto_send && hasAutopilot && (
        <p className="muted" role="status">
          Công tắc gửi tự động của shop đang tắt (chỉ lưu nháp Learning).
        </p>
      )}
      {c && (
        <p className={c.calibrated ? "" : "muted"} role="status">
          Đã gán {c.labels}/{c.needs.labels} nhãn
          {c.kappa !== null && <> · đồng thuận với giám khảo (kappa) {c.kappa}</>}
          {c.calibrated ? " · giám khảo đã hiệu chỉnh" : " · chưa đủ để tin điểm giám khảo"}
        </p>
      )}
      <h2>{t.shadow.blindSummaryTitle}</h2>
      {sum.data && sum.data.intents.length === 0 && <p className="muted">{t.shadow.emptyBlind}</p>}
      {sum.data && sum.data.intents.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Ý định</th>
              <th>Được chấm</th>
              <th>Gửi được</th>
              <th>Sai</th>
              <th>Chưa ai trả lời</th>
              <th>Bot nhanh hơn</th>
              <th>Tự trả lời (nguồn mù)</th>
            </tr>
          </thead>
          <tbody>
            {sum.data.intents.map((i) => (
              <tr key={i.intent ?? "-"}>
                <td>{i.intent ?? "—"}</td>
                <td>
                  {i.scored}/{i.total}
                </td>
                <td>{pct(i.sendable_rate)}</td>
                <td>{pct(i.wrong_rate)}</td>
                <td>{i.unanswered}</td>
                <td>{i.median_bot_lead_s === null ? "—" : `${Math.round(i.median_bot_lead_s / 60)} phút`}</td>
                <td title={i.not_ready_because.join("; ")}>
                  {(() => {
                    const item = i.intent ? apByIntent.get(i.intent) : undefined;
                    if (item?.state === "autopilot") {
                      return (
                        <span className="row">
                          <span className="badge approved">Đang tự trả lời</span>
                          {isOwner && i.intent && (
                            <button
                              type="button"
                              className="link"
                              disabled={disableAp.isPending}
                              onClick={() => disableAp.mutate(i.intent!)}
                            >
                              Tắt
                            </button>
                          )}
                        </span>
                      );
                    }
                    if (isOwner && i.intent && item?.can_enable) {
                      return (
                        <button
                          type="button"
                          disabled={enableAp.isPending}
                          onClick={() => {
                            setApError(null);
                            enableAp.mutate(
                              { intent: i.intent!, source: item.enable_source ?? undefined },
                              {
                                onError: (e) =>
                                  setApError(e instanceof ApiError ? e.message : "Không bật được."),
                              },
                            );
                          }}
                        >
                          Bật tự trả lời
                        </button>
                      );
                    }
                    if (item?.demote_reason) {
                      return `Đã hạ cấp: ${item.demote_reason}`;
                    }
                    return i.ready ? "Đủ điều kiện đề xuất" : i.not_ready_because[0];
                  })()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h2>Nguồn đã thấy — Learning (đo theo mức sửa, 14 ngày)</h2>
      {sum.data && (sum.data.learning_intents ?? []).length === 0 && (
        <p className="muted">Chưa có nháp đã hiện cho nhân viên.</p>
      )}
      {sum.data && (sum.data.learning_intents ?? []).length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Ý định</th>
              <th>Đã chọn</th>
              <th>Dùng nguyên</th>
              <th>Sửa nhẹ</th>
              <th>Bỏ</th>
              <th>Gửi được</th>
              <th>Sai</th>
              <th>Tự trả lời (nguồn Learning)</th>
            </tr>
          </thead>
          <tbody>
            {(sum.data.learning_intents ?? []).map((i) => (
              <tr key={i.intent ?? "-"}>
                <td>{i.intent ?? "—"}</td>
                <td>
                  {i.scored}/{i.total}
                </td>
                <td>{pct(i.as_is_rate)}</td>
                <td>{pct(i.minor_edit_rate)}</td>
                <td>{pct(i.discarded_rate)}</td>
                <td>{pct(i.sendable_rate)}</td>
                <td>{pct(i.wrong_rate)}</td>
                <td title={i.not_ready_because.join("; ")}>
                  {i.ready ? "Đủ điều kiện đề xuất" : i.not_ready_because[0]}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <h2>Chấm mẫu tin bot đã tự gửi (7 ngày, tối đa 10 tin/ngày/ý định)</h2>
      {apReplies.data && apReplies.data.items.length === 0 && (
        <p className="muted">Chưa có tin bot tự gửi nào cần chấm mẫu.</p>
      )}
      <ul className="plain stack">
        {apReplies.data?.items.map((r) => (
          <li key={r.message_id}>
            <article className="card">
              <div className="row">
                <small className="muted">{r.intent}</small>
                {r.owner_label && <span className="badge">{r.owner_label.label}</span>}
                {r.followups
                  .filter((f) => f.kind !== "owner_label")
                  .map((f) => (
                    <span key={f.kind} className="badge">
                      {f.kind}
                    </span>
                  ))}
              </div>
              <p className="pre">
                <strong>Khách:</strong> {r.customer_text}
              </p>
              <p className="pre">
                <strong>Trợ lý tự động:</strong> {r.bot_text}
              </p>
              <div className="row" role="group" aria-label="Chấm mẫu tin bot">
                <button
                  type="button"
                  disabled={labelReply.isPending}
                  onClick={() => labelReply.mutate({ messageId: r.message_id, label: "correct" })}
                >
                  Đúng
                </button>
                <button
                  type="button"
                  disabled={labelReply.isPending}
                  onClick={() => labelReply.mutate({ messageId: r.message_id, label: "minor_edit" })}
                >
                  Gửi được nhưng nên sửa
                </button>
                <button
                  type="button"
                  disabled={labelReply.isPending}
                  onClick={() =>
                    labelReply.mutate({ messageId: r.message_id, label: "wrong", wrongFact: true })
                  }
                >
                  Sai số tiền / sản phẩm
                </button>
              </div>
            </article>
          </li>
        ))}
      </ul>
      <h2>Gán nhãn</h2>
      {list.isPending && <p className="state">Đang tải…</p>}
      {list.data && list.data.items.length === 0 && <p className="muted">Chưa có cặp nào chờ gán nhãn.</p>}
      <ul className="plain stack">
        {list.data?.items.map((x) => (
          <li key={x.id}>
            <article className="card" aria-label={`Cặp ${x.intent ?? ""}`}>
              <small className="muted">{x.intent ?? "—"}</small>
              <p className="pre">
                <strong>Khách:</strong> {x.customer}
              </p>
              <p className="pre">
                <strong>Nháp của bot:</strong> {x.draft}
              </p>
              <p className="pre">
                <strong>Nhân viên đã gửi:</strong> {x.staff}
              </p>
              <p className="muted">
                Giám khảo: {LABELS[x.judge.label]}
                {x.judge.rationale && <> — {x.judge.rationale}</>}
              </p>
              <div className="row" role="group" aria-label="Nhãn của bạn">
                {(Object.keys(LABELS) as Label[]).map((l) => (
                  <button key={l} type="button" disabled={label.isPending} onClick={() => label.mutate({ id: x.id, label: l })}>
                    {LABELS[l]}
                  </button>
                ))}
              </div>
            </article>
          </li>
        ))}
      </ul>
    </div>
  );
}
