<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/header.webp" width="100%" alt="Atlas: Nền tảng trợ lý chăm sóc khách hàng và chốt đơn AI đa kênh.">
</p>

<h1 align="center">Atlas</h1>

<p align="center">
  <a href="README.md">English</a> · <strong>Tiếng Việt</strong>
</p>

<p align="center">
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/ci.yml?branch=main&style=flat-square&logo=githubactions&logoColor=white&label=CI" alt="CI"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/codeql.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/codeql.yml?branch=main&style=flat-square&logo=github&logoColor=white&label=CodeQL" alt="CodeQL"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/security.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/security.yml?branch=main&style=flat-square&logo=trivy&logoColor=white&label=Security" alt="Security"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/images.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/images.yml?branch=main&style=flat-square&logo=docker&logoColor=white&label=Images" alt="Images"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/actions/workflows/infra.yml"><img src="https://img.shields.io/github/actions/workflow/status/ziu222/assistance-chatbot/infra.yml?branch=main&style=flat-square&logo=terraform&logoColor=white&label=Infra" alt="Infra"></a>
  <a href="https://github.com/ziu222/assistance-chatbot/releases"><img src="https://img.shields.io/github/v/release/ziu222/assistance-chatbot?display_name=tag&style=flat-square&logo=semanticrelease&logoColor=white&label=Release" alt="Release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=flat-square&logo=opensourceinitiative&logoColor=white" alt="License: MIT"></a>
</p>

<p align="center">
  <strong>Nền tảng trợ lý AI chăm sóc khách hàng &amp; chốt đơn đa kênh có con người kiểm soát (Human-in-the-Loop).</strong><br/>
  Widget Shadow DOM cô lập, trang chat độc lập <code>/c/{key}</code>, Facebook Messenger &amp; Zalo OA — gom về một Hộp thư duy nhất, AI kiếm quyền tự động từng bước.
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Thiết kế cho An toàn</strong>
      <ul>
        <li><strong>Runtime chỉ viết nháp:</strong> <code>agent_runtime</code> bị khóa bởi AST test, cấm import <code>outbound</code> hay ghi <code>messages</code>.</li>
        <li><strong>Cổng gửi Fail-Closed:</strong> mọi tin tự động qua kiểm tra xác định; nháp bị chặn rơi về Learning.</li>
        <li><strong>Không bịa tiền tệ:</strong> chuẩn ISO-4217 đơn vị nhỏ nhất + <code>convert_currency="false"</code>.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Thiết kế cho Vận hành</strong>
      <ul>
        <li><strong>Thang tin cậy 4 bước:</strong> Manual → Shadow → Learning → Autopilot theo từng intent.</li>
        <li><strong>Đa ngôn ngữ sẵn sàng:</strong> gói khai báo <code>LocalePack</code> (<code>vi</code>, <code>en</code>, <code>ja</code>) giữ 100% Prompt Cache.</li>
        <li><strong>Triển khai linh hoạt:</strong> Docker Compose + Prometheus/Grafana, Demo $0/tháng, hoặc AWS Terraform.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Thang tin cậy: Manual → Shadow → Learning → Autopilot

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png" width="100%" alt="Sơ đồ thang tin cậy Atlas: Manual, Shadow, Learning, Readiness Gate, Autopilot và Auto-Demote.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/trust-ladder.html](docs/diagrams/trust-ladder.html)

| Chế độ | Trải nghiệm khách hàng | Vai trò AI | Cổng kiểm soát chất lượng |
|---|---|---|---|
| **Manual** | Nhân viên trả lời trực tiếp 100% | Đứng ngoài hội thoại | Dữ liệu nền câu trả lời thật của nhân viên |
| **Shadow** | Nhân viên trả lời trực tiếp 100% | Viết nháp ngầm (không hiện lên Inbox) | LLM Judge hiệu chuẩn chấm cặp `(nháp AI, câu thật)` |
| **Learning** | Nhân viên gửi phản hồi từ Inbox | Hiện nháp để dùng, sửa hoặc bỏ qua | Chỉnh sửa thành ứng viên tri thức phát hành qua cổng eval |
| **Autopilot** | Bot tự trả lời **chỉ** ở intent đạt chuẩn | Đi qua cổng gửi Fail-Closed | Giám sát sau gửi tự hạ cấp intent lỗi về Learning |

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Điều kiện bật Autopilot &amp; Chống trôi cấu hình</strong>
      <ul>
        <li><strong>Readiness gate:</strong> ≥ 30 cặp Shadow ngầm trên model chính, judge đã hiệu chuẩn, ≥ 85% đạt chuẩn, ≤ 2% sai, 0 xung đột giá/chính sách.</li>
        <li><strong>Bảo vệ lệch cấu hình:</strong> đổi template, prompt hoặc model route tự động chặn bằng <code>config_changed</code> tới khi kiểm chứng lại.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Phát hành Tri thức &amp; Học Quy trình Đơn</strong>
      <ul>
        <li><strong>Cổng eval tri thức:</strong> chặn bản phát hành Learning gây tụt điểm; chủ shop sửa tay tự hạ cấp riêng intent bị ảnh hưởng (<code>eval_regressed</code>).</li>
        <li><strong>Gợi ý trường đơn hàng:</strong> <code>filled_fields</code> từ đơn xác nhận tạo gợi ý để chủ shop duyệt thành bản <code>OrderFlow</code> mới.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Kiến trúc hệ thống

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png" width="100%" alt="Sơ đồ kiến trúc hệ thống Atlas: Widget, Admin Inbox, FastAPI API + SSE, Redis Pub/Sub, Outbox Relay, PostgreSQL 17, Workers và LLM Failover.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/atlas-architecture.html](docs/diagrams/atlas-architecture.html)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Đảm bảo Dữ liệu &amp; Cô lập</strong>
      <ul>
        <li><strong>Thu nhận đúng 1 lần &amp; Outbox:</strong> unique index + <code>sequence</code> liên tục dưới khóa dòng (<a href="docs/adr/0013-idempotency-sequence-outbox.md">ADR-0013</a>).</li>
        <li><strong>Cô lập đa tenant chặt chẽ:</strong> khóa ngoại tổng hợp <code>(tenant_id, id)</code> &amp; PostgreSQL RLS (<a href="docs/adr/0014-tenant-context-customer-identity.md">ADR-0014</a>).</li>
        <li><strong>Xóa dữ liệu cá nhân (PII):</strong> một thao tác có CSRF ẩn danh khách, liên kết kênh, tin nhắn và đơn hàng trong 1 transaction.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Kênh, Realtime &amp; LLM Failover</strong>
      <ul>
        <li><strong>Widget cô lập:</strong> Shadow DOM <code>loader.js</code> (≈ 2.3 kB gzip), Bearer JWT, CSP <code>frame-ancestors</code> động, trang <code>/c/{key}</code> (<a href="docs/adr/0017-widget-iframe-token-origin.md">ADR-0017</a>).</li>
        <li><strong>SSE chỉ phát tín hiệu:</strong> Outbox relay (<code>SKIP LOCKED</code>) → Redis pub/sub → SSE (<a href="docs/adr/0018-realtime-sse-signals.md">ADR-0018</a>).</li>
        <li><strong>Model phi trạng thái:</strong> tri thức lưu PostgreSQL + failover Anthropic/OpenAI (<a href="docs/adr/0015-llm-provider-abstraction-and-failover.md">ADR-0015</a>, <a href="docs/adr/0030-stateless-model-durable-knowledge.md">ADR-0030</a>).</li>
      </ul>
    </td>
  </tr>
</table>

<details>
<summary><strong>Xem sơ đồ Ranh giới Module &amp; Luồng Đa Kênh Hợp Nhất</strong></summary>

<br/>

Test AST trong `backend/tests/unit/test_architecture.py` bảo vệ ranh giới Clean Architecture (chỉ `outbound` ghi tin bot/hệ thống vào `messages`; tầng `domain/` không import I/O).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png" width="100%" alt="Sơ đồ ranh giới module Atlas">
</picture>

> Light: [docs/diagrams/module-boundaries.html](docs/diagrams/module-boundaries.html) · Dark: [docs/diagrams/module-boundaries-dark.html](docs/diagrams/module-boundaries-dark.html)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png" width="100%" alt="Sơ đồ luồng đa kênh Atlas">
</picture>

> Light: [docs/diagrams/multichannel-flow.html](docs/diagrams/multichannel-flow.html) · Dark: [docs/diagrams/multichannel-flow-dark.html](docs/diagrams/multichannel-flow-dark.html)

</details>

---

## Đường ống kiểm soát Autopilot (Cổng gửi Fail-Closed)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png" width="100%" alt="Sơ đồ đường ống kiểm soát gửi tự động 13 quy tắc của Atlas.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/autopilot-pipeline.html](docs/diagrams/autopilot-pipeline.html)

<table>
  <tr>
    <td width="55%" valign="top">
      <strong>Thứ tự kiểm tra cổng gửi (<code>outbound/domain/gate.py</code>)</strong>
      <ol>
        <li><code>kill_switch</code> — tenant tắt <code>ai_enabled</code> hoặc <code>auto_send</code></li>
        <li><code>intent_not_enabled</code> — intent bị cấm hoặc chưa bật <code>autopilot</code></li>
        <li><code>locale_pack_missing</code> / <code>locale_not_enabled</code> — ngôn ngữ chưa mở khóa</li>
        <li><code>config_changed</code> — template, prompt hoặc model route bị thay đổi</li>
        <li><code>model_not_primary</code> — nháp viết bởi model dự phòng (rơi về Learning)</li>
        <li><code>not_grounded</code> — thiếu nguồn hoặc rớt kiểm tra <code>validate_draft</code></li>
        <li><code>needs_human</code> — nháp yêu cầu chuyển nhân viên</li>
        <li><code>order_flow</code> — hội thoại đang thu thập phiếu đặt hàng</li>
        <li><code>product_mismatch</code> — khách hỏi đúng SKU nhưng nháp không trích nguồn</li>
        <li><code>handling</code> — hội thoại không còn ở trạng thái <code>bot</code> / <code>open</code></li>
        <li><code>stale</code> — có tin mới hơn (kiểm lại dưới khóa <code>FOR UPDATE</code>)</li>
        <li><code>bot_streak</code> — ≥ 3 tin bot liên tiếp chưa có khách trả lời</li>
        <li><code>channel</code> / <code>catalog_stale</code> — cửa sổ kênh, hạn mức hoặc sync cũ</li>
      </ol>
    </td>
    <td width="45%" valign="top">
      <strong>Tín hiệu tự hạ cấp sau khi gửi</strong>
      <ul>
        <li>Nhân viên sửa/đính chính trong 10 phút sau tin bot</li>
        <li>Khách phản ứng tiêu cực trong 24 giờ</li>
        <li>Chủ shop/nhân viên gắn nhãn sai trực tiếp ở Inbox</li>
        <li>Xung đột số tiền đa tiền tệ với catalog/tri thức</li>
      </ul>
      <details>
        <summary><strong>Cây quyết định ai trả lời lượt tin vào</strong></summary>
        <br/>
        <picture>
          <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-dark.png">
          <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png">
          <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png" width="100%" alt="Cây quyết định lượt tin vào">
        </picture>
      </details>
    </td>
  </tr>
</table>

---

## Đa ngôn ngữ, Đa tiền tệ & Hạ tầng chịu lỗi

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-multilingual.webp" width="100%" alt="Banner kiến trúc Đa ngôn ngữ & Đa tiền tệ của Atlas.">
</p>

> Đặc tả thiết kế: [07 — Đa ngôn ngữ & Toàn cầu hóa](docs/design/07-multilingual-and-globalization.md) · Quyết định kiến trúc: [ADR-0040](docs/adr/0040-multilingual-locale-packs-and-currency.md)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong><code>LocalePack</code> khai báo &amp; Tiền tệ ISO-4217</strong>
      <ul>
        <li><strong>Lõi không rẽ nhánh ngôn ngữ:</strong> rule, cụm từ handoff, <code>order_claim_patterns</code> và nhãn đơn hàng nạp từ TOML bất biến (<code>vi</code>, <code>en</code>, <code>ja</code>).</li>
        <li><strong>Nhận diện chống nhấp nháy:</strong> kiểm đa chữ viết (<code>&lt; 0.5 ms</code>), giữ nguyên ngữ cảnh với câu ngắn (<code>"OK"</code>, <code>"XL"</code>, SKU), tôn trọng <code>staff_override</code>.</li>
        <li><strong>Đa tiền tệ &amp; E.164:</strong> tách chính xác đơn vị nhỏ nhất cho <code>VND</code>, <code>USD</code>, <code>EUR</code>, <code>JPY</code>, <code>THB</code>, <code>SGD</code> và SĐT quốc tế.</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Giữ nguyên Prompt Cache &amp; Giao diện i18n</strong>
      <ul>
        <li><strong>Bảo toàn 100% prefix cache:</strong> giữ cố định <code>SAFETY + DRAFT + &lt;knowledge&gt;</code>; gắn <code>&lt;reply_policy convert_currency="false"&gt;</code> ở phần đuôi động.</li>
        <li><strong>Tìm kiếm xuyên ngôn ngữ:</strong> <code>search_products(query, catalog_query)</code> hợp nhất truy vấn gốc &amp; bản dịch trên <code>pg_trgm</code>.</li>
        <li><strong>Widget &amp; Inbox i18n:</strong> <code>data-lang</code>, <code>AtlasChat.setLocale()</code> (nạp động <code>ja</code>), tầng <code>frontend/src/shared/i18n/</code>, ghim ngôn ngữ từng hội thoại.</li>
      </ul>
    </td>
  </tr>
</table>

---

## Quy trình đặt hàng & Đánh giá AI (Evals)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png" width="100%" alt="Sơ đồ quy trình đặt hàng Atlas">
</picture>

> Light: [docs/diagrams/order-flow.html](docs/diagrams/order-flow.html) · Dark: [docs/diagrams/order-flow-dark.html](docs/diagrams/order-flow-dark.html) · Cổng Evals: [docs/evals/README.md](docs/evals/README.md)

| Bộ dữ liệu (`backend/evals/`) | Quy mô | Mục đích |
|---|---|---|
| **Sim-Shop Benchmark** (`sim_shop/tasks.json`) | **545+ ca** · **23 nhóm** | Đo grounding, chống bịa giá, chính sách, prompt injection, tiếng Việt khẩu ngữ, đa ý định, ca biên đặt hàng, hỗ trợ đa ngôn ngữ `en`/`ja` |
| **Shop giả lập đa ngành** (`sim_shop/shops/`) | **12 shop** · **4 ngành** | Mỹ phẩm, Thời trang, Gia dụng, Công nghệ (`catalog.csv`, `faq.json`, `policy.md`, `orders.json`) |
| **Judge & Authoring** | **32 cặp vàng** + **20 ca** | Hiệu chuẩn Shadow Judge + đánh giá Brand Voice & tóm tắt handoff 3 dòng |
| **Eval Pipeline 4 Trụ cột** (`pipeline/`) | **Data · Quality · Ops · Cost** | Bộ chuyển đổi Bitext, cổng SLA offline/live LLM, báo cáo tối ưu chi phí ([Báo cáo Pipeline](docs/reports/2026-12-09-pipeline-optimization-report.md)) |
| **Cổng hồi quy CI** (`baseline.json`) | Mọi PR (`--fake`) | Wilson 95% CI, kiểm định McNemar theo cặp (`compare_runs.py`), ngân sách token & p95 latency |

---

## Giao diện Vận hành (Operate-Mode UI) & Tầng Nghiệp vụ Chuẩn ERP (BLL)

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Admin Inbox SPA &amp; Customer Chat Widget</strong>
      <ul>
        <li><strong>Hệ thống thiết kế Operate-mode:</strong> Tailwind CSS v4, <code>lucide-react</code>, <code>sonner</code>, giao diện Sáng/Tối (Light/Dark), <code>tabular-nums</code> và độ tương phản chuẩn WCAG.</li>
        <li><strong>Hộp thư 3 cột thân thiện:</strong> menu nhóm theo luồng việc, tìm kiếm hội thoại tức thì, cột Right Inspector đóng/mở được (tổng quan kênh/trạng thái, thao tác nhanh, đơn hàng, khách liên kết, xóa PII) và Hướng dẫn bắt đầu nhanh 3 bước.</li>
        <li><strong>Chat Widget siêu nhẹ:</strong> CSS hỗ trợ Light/Dark đồng bộ tông Emerald Ink, giữ <code>loader.js</code> chỉ <strong>2.28 kB gzip</strong> (dưới ngưỡng <code>4 kB</code> của ADR-0017).</li>
      </ul>
    </td>
    <td width="50%" valign="top">
      <strong>Tầng Nghiệp vụ Chuẩn ERP (Business Logic Layer)</strong>
      <ul>
        <li><strong>Backend Shared BLL (<code>shared/application/bll.py</code>):</strong> <code>ActorContext</code>, hợp đồng CQS <code>CommandHandler</code>/<code>QueryHandler</code>, tự động ánh xạ <code>BusinessRuleViolation</code> sang lỗi HTTP chuẩn.</li>
        <li><strong>Value Objects &amp; RBAC:</strong> <code>MicroUsdBudget</code> chính xác bằng <code>Decimal</code> + ma trận phân quyền <strong>19 capability</strong> (<code>staff &lt; admin &lt; owner</code>) đồng bộ Backend &amp; Frontend.</li>
        <li><strong>Frontend Domain Core (<code>shared/domain/</code>):</strong> tập trung <code>money.ts</code>, <code>permissions.ts</code> và danh mục dịch lỗi nghiệp vụ <code>formatBusinessError()</code>.</li>
      </ul>
    </td>
  </tr>
</table>

| Giai đoạn ERP BLL | Phạm vi triển khai | Trạng thái |
|---|---|---|
| **B1 · Nền tảng BLL Chung** | `MicroUsdBudget`, ma trận RBAC 19 quyền, `ActorContext`, CQS protocols, Frontend `shared/domain/` | **Đã hoàn thành** |
| **B2 · Readiness &amp; Thiết lập 1 chạm** | `GET /workspace/readiness`, `BotSilenceReasonResolver`, kích hoạt nhanh an toàn | **Đã hoàn thành** |
| **B3 · Bàn làm việc CSKH Hợp nhất** | Lọc Cần xử lý / Có đơn ngay tại Hộp thư, chẩn đoán lý do AI dừng, tự nhận khi trả lời | **Đã hoàn thành** |
| **B4 · Quản lý Đơn hàng (OMS Lite)** | Xác nhận đơn theo `OrderFlowConfig`, khóa giá/tiền tệ tại thời điểm chốt, `redirected_external`, audit log (`0035`) | **Đã hoàn thành** |
| **B5 · Kho Tri thức MDM &amp; Lịch làm việc** | `SourceOwnershipRule` MDM, đồng bộ catalog Shopee/TikTok Sandbox→Live (`TokenRefreshCoordinator`), mẫu 6 chủ đề &amp; preset lịch (`0036`) | **Đã hoàn thành** |
| **B6 · Trung tâm Tin cậy AI 4 Cấp** | Thang tin cậy 4 cấp, thanh ngân sách FinOps, `ChannelAutopilotCap`, chặn link ngoài/lặp 24h, Expert Drawer &amp; ADR-0041 (`0037`) | **Đã hoàn thành** |
| **B7 · Adapter Chat Sàn &amp; Aggregator** | Webhook raw-body HMAC &amp; sender cho Shopee Direct, TikTok Shop Direct, Pancake Bridge dưới cùng `NormalizedChannelEvent` (`0038`) | **Đã hoàn thành** |

---

## Cấu trúc thư mục & Chỉ mục tài liệu

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-workspace.webp" width="100%" alt="Banner cấu trúc monorepo Atlas gồm backend, widget, frontend, e2e, deploy và docs.">
</p>

<table>
  <tr>
    <td width="50%" valign="top">
      <strong>Các module chính</strong>
      <table>
        <tr><td><code>backend/</code></td><td>FastAPI Modular Monolith, lõi ERP BLL, Alembic, workers, unit/Postgres test, eval harness</td></tr>
        <tr><td><code>widget/</code></td><td>Shadow DOM <code>loader.js</code> (2.28 kB gzip) + React iframe Sáng/Tối (<code>/w/{key}</code>, <code>/c/{key}</code>)</td></tr>
        <tr><td><code>frontend/</code></td><td>Admin Inbox SPA (React, TS, Tailwind v4, TanStack Query, FSD + <code>shared/domain/</code>) + <code>vercel.json</code></td></tr>
        <tr><td><code>e2e/</code></td><td>Playwright E2E (chat, trang độc lập, liên kết khách, xóa PII, XSS, SSE)</td></tr>
        <tr><td><code>deploy/</code></td><td>Docker Compose + Observability, Live Demo $0, AWS Terraform</td></tr>
        <tr><td><code>scripts/</code></td><td><code>bump_version.py</code>, <code>validate_tag.py</code>, đóng gói release</td></tr>
      </table>
    </td>
    <td width="50%" valign="top">
      <strong>Chỉ mục tài liệu (<a href="docs/README.md">docs/README.md</a>)</strong>
      <table>
        <tr><td><strong>Design Specs</strong></td><td><a href="docs/design/README.md">Bước 1–6 (01 → 07)</a></td></tr>
        <tr><td><strong>ADRs</strong></td><td><a href="docs/adr/README.md">23 quyết định (ADR-0008 – ADR-0040)</a></td></tr>
        <tr><td><strong>Hướng dẫn</strong></td><td><a href="docs/guides/01-test-pipeline.md">Luồng E2E</a> · <a href="docs/guides/02-local-development.md">Dev Local</a> · <a href="docs/guides/03-channel-integrations.md">Kênh</a> · <a href="docs/guides/04-running-evals.md">Evals</a> · <a href="docs/guides/05-deployment-and-release.md">Release</a></td></tr>
        <tr><td><strong>Nhúng web</strong></td><td><a href="docs/embed/README.md">WordPress, Shopify, Haravan, Sapo, Wix, Webflow, SPA</a></td></tr>
        <tr><td><strong>Vận hành &amp; Báo cáo</strong></td><td><a href="docs/ops/runbook.md">Runbook</a> · <a href="docs/runbooks/outbox.md">Outbox</a> · <a href="docs/reports/2026-12-09-pipeline-optimization-report.md">Báo cáo Pipeline</a> · <a href="docs/reports/2026-12-09-step6-multilingual-audit.md">Audit Bước 6</a> · <a href="CHANGELOG.md">Changelog</a></td></tr>
      </table>
    </td>
  </tr>
</table>

---

## Bảo mật, Đóng gói & Triển khai

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-security-deploy.webp" width="100%" alt="Banner Bảo mật chuỗi cung ứng, GHCR và Triển khai hạ tầng.">
</p>

| Trụ cột | Triển khai thực tế |
|---|---|
| **Bảo mật chuỗi cung ứng** | Mọi GitHub Action pin full commit SHA · **CodeQL** (Python & TS) · **Trivy** (`fs`, `config`, container SARIF) · **Gitleaks** · `pip-audit` & `npm audit` · Dependabot |
| **GHCR & Phát hành SemVer** | Multi-stage non-root images (`backend` `UID 10001`, `frontend` `nginx-unprivileged`) kèm **SPDX SBOM** & **SLSA Provenance** · `bump_version.py` + `SHA256SUMS.txt` + cổng `loader.js <= 4 kB` |
| **Mô hình triển khai** | **Local + Observability:** `deploy/local/` (Prometheus + Grafana) · **Live Demo `$0/tháng`:** [deploy/free-stack](deploy/free-stack/README.md) · **AWS Production IaC:** [deploy/aws](deploy/aws/README.md) (Terraform + OIDC + `tflint`) |

---

## Chạy nhanh trên máy local & Kiểm thử

<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/section-quickstart.webp" width="100%" alt="Banner chạy nhanh local và bộ kiểm thử tự động.">
</p>

Yêu cầu **Docker**, **[uv](https://docs.astral.sh/uv/)** và **Node LTS**:

```bash
make dev-infra          # Khởi chạy PostgreSQL 17 (pgvector) + Redis
make lint               # Ruff + TypeScript typecheck + build Widget
make test               # Chạy toàn bộ test Backend + Frontend + Widget
make prod-up            # Chạy full stack Docker + Prometheus & Grafana
```

<details>
<summary><strong>Xem hướng dẫn chi tiết từng bước, Seed dữ liệu &amp; Playwright E2E</strong></summary>

```powershell
# 1. Hạ tầng & migration
docker compose up -d postgres redis
cd backend; uv sync --extra dev; uv run alembic upgrade head

# 2. Tạo tenant mẫu (mật khẩu ngẫu nhiên in 1 lần)
uv run python -m app.entrypoints.cli seed --tenant "Shop A" --email owner@shop.test --origin http://localhost:5500

# 3. Chạy từng tiến trình (xem backend/.env.example cho WEBCHAT_TOKEN_SECRETS)
cd backend; uv run uvicorn app.entrypoints.api:app --port 8000
cd backend; uv run python -m app.entrypoints.worker
cd backend; uv run python -m app.entrypoints.agent_worker
cd widget; npm ci; npm run build
cd frontend; npm ci; npm run dev
cd backend; uv run python -m http.server 5500 -d ../widget/demo
```

- **Trang demo widget:** `http://localhost:5500/?key=<public_key>`
- **Admin Inbox:** `http://localhost:5173`
- **Health & metrics:** `/health`, `/health/ready`, `/metrics` (runbook: [docs/ops/runbook.md](docs/ops/runbook.md))

```powershell
# Kiểm thử đầy đủ Backend & Playwright E2E
cd backend; uv run ruff check .; uv run pytest
cd e2e; npm ci; npx playwright test
```

</details>
