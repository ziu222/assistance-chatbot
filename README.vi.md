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
  Khách hàng nhắn tin qua Widget nhúng Shadow DOM, trang chat độc lập (<code>/c/{key}</code>), Facebook Messenger hoặc Zalo OA; nhân viên trả lời trên một Hộp thư duy nhất; AI kiếm quyền tự động từng bước qua thang đo tin cậy.
</p>

---

## Thang tin cậy: Manual → Shadow → Learning → Autopilot

Atlas không bao giờ thả LLM tự trả lời khách ngay từ ngày đầu. Mỗi cửa hàng đi qua 4 chế độ rõ ràng và chỉ bật **Autopilot theo từng ý định (intent)** đã được chứng minh chất lượng:

| Chế độ | Trải nghiệm khách hàng | AI thực hiện | Cách đo lường chất lượng |
|---|---|---|---|
| **Manual** | Nhân viên trả lời trực tiếp 100% | Đứng ngoài hội thoại | Dữ liệu nền câu trả lời thật của nhân viên |
| **Shadow** | Nhân viên trả lời trực tiếp 100% | Viết nháp ngầm phía sau (không hiện lên Inbox) | LLM Judge đã hiệu chuẩn chấm từng cặp `(nháp AI, câu trả lời thật)` |
| **Learning** | Nhân viên gửi phản hồi từ Inbox | Hiện bản nháp để nhân viên dùng, sửa hoặc bỏ qua | Chỉnh sửa của nhân viên trở thành ứng viên tri thức phát hành qua cổng eval |
| **Autopilot** | Bot tự trả lời **chỉ** ở các intent đã đạt chuẩn | Mọi câu trả lời đi qua **cổng gửi 13 quy tắc fail-closed** | Giám sát sau gửi (nhân viên sửa, phản hồi tiêu cực 24h, lệch giá) tự động hạ cấp về Learning |

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/trust-ladder-light.png" width="100%" alt="Sơ đồ thang tin cậy Atlas: Manual, Shadow, Learning, Readiness Gate, Autopilot và Auto-Demote.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/trust-ladder.html](docs/diagrams/trust-ladder.html)

---

## Kiến trúc hệ thống

Atlas được xây dựng theo kiến trúc **FastAPI Modular Monolith (Clean Architecture 4 tầng)** trên **PostgreSQL 17 (`pgvector`)** và **Redis**, với ranh giới phụ thuộc giữa `domain / application / infrastructure / presentation` được kiểm tra tự động bằng AST unit test ([`backend/tests/unit/test_architecture.py`](backend/tests/unit/test_architecture.py)).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/atlas-architecture-light.png" width="100%" alt="Sơ đồ kiến trúc hệ thống Atlas: Widget, Admin Inbox, FastAPI API + SSE, Redis Pub/Sub, Outbox Relay, PostgreSQL 17, Workers và LLM Failover.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/atlas-architecture.html](docs/diagrams/atlas-architecture.html)

### Các cam kết kiến trúc cốt lõi
- **Thu nhận tin nhắn đúng 1 lần & Transactional Outbox:** Chống trùng tin nhắn bằng unique index, cấp số thứ tự `sequence` liên tục dưới khóa dòng cùng transaction với bản ghi outbox — [ADR-0013](docs/adr/0013-idempotency-sequence-outbox.md).
- **Cô lập đa tenant chặt chẽ phía server:** Khóa ngoại tổng hợp `(tenant_id, id)` và PostgreSQL Row-Level Security (RLS) — [ADR-0014](docs/adr/0014-tenant-context-customer-identity.md).
- **Widget nhúng cô lập & trang chat độc lập:** `loader.js` (`≈ 2.1 kB` gzip, ngân sách phát hành `4 kB`) chạy trong closed Shadow DOM, iframe `/w/{key}` dùng Bearer JWT (không qua `postMessage`), CSP `frame-ancestors` động (hỗ trợ wildcard một cấp opt-in + tín hiệu nhúng thụ động không SSRF), và trang chat độc lập `/c/{key}` (`frame-ancestors 'none'`) — [ADR-0017](docs/adr/0017-widget-iframe-token-origin.md).
- **Đa kênh hợp nhất:** Gom Webchat, Facebook Messenger và Zalo OA về chung `NormalizedChannelEvent` & `outbound_deliveries`, xác minh chữ ký webhook HMAC, mã hóa credentials bằng Fernet — [ADR-0036](docs/adr/0036-unified-multichannel-inbox.md).
- **Xóa dữ liệu cá nhân khách (PII erasure):** Một thao tác của nhân viên (`POST /api/v1/customers/{id}/erase-pii`, có CSRF) ẩn danh khách, định danh kênh và liên kết khách, đóng hội thoại, xóa nội dung tin nhắn, tóm tắt handoff và thông tin khách trong phiếu đặt hàng trong một transaction lọc theo tenant.
- **Học quy trình đặt hàng:** Đơn đã xác nhận ghi lại các trường khách thực sự điền (`filled_fields`); inbox gợi ý thêm/bớt trường bắt buộc khi đủ mẫu, chủ shop duyệt thì phát hành bản `OrderFlow` mới có phiên bản.
- **Model không lưu trạng thái, tri thức bền vững trong DB:** Giá, tồn kho và chính sách sống trong các bản phát hành PostgreSQL có kiểm soát phiên bản; tự động failover giữa Anthropic và OpenAI — [ADR-0015](docs/adr/0015-llm-provider-abstraction-and-failover.md), [ADR-0030](docs/adr/0030-stateless-model-durable-knowledge.md).

### Ranh giới module

Test AST trong `backend/tests/unit/test_architecture.py` làm hỏng build nếu `agent_runtime` import module phía gửi tin hoặc ghi `messages`, nếu module nào ngoài `outbound` ghi `messages` bằng SQL thô, nếu file nào ngoài `outbound/ai_reply.py` ghi tin bot, hoặc nếu tầng `domain/` import thư viện I/O.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/module-boundaries-light.png" width="100%" alt="Atlas module boundaries: integration and inbox write customer and staff messages through conversation; only outbound writes bot and system messages; agent_runtime is fenced to draft-only agent_drafts; domain layers stay free of I/O.">
</picture>

> Light: [docs/diagrams/module-boundaries.html](docs/diagrams/module-boundaries.html) · Dark: [docs/diagrams/module-boundaries-dark.html](docs/diagrams/module-boundaries-dark.html)

### Luồng đa kênh hợp nhất

Mỗi kênh là một adapter hai chiều: webhook vào được xác minh chữ ký, chống trùng và chuẩn hóa thành `NormalizedChannelEvent`; tin trả lời đi ra qua `outbound_deliveries` sau khi send gate kiểm `ChannelCapabilities` của từng kênh — [ADR-0036](docs/adr/0036-unified-multichannel-inbox.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/multichannel-flow-light.png" width="100%" alt="Atlas multi-channel flow: Webchat, Messenger and Zalo OA pass verified channel adapters into ReceiveInboundMessage, PostgreSQL and the outbox relay to the unified inbox; DeliveryWorker sends replies back through each provider API.">
</picture>

> Light: [docs/diagrams/multichannel-flow.html](docs/diagrams/multichannel-flow.html) · Dark: [docs/diagrams/multichannel-flow-dark.html](docs/diagrams/multichannel-flow-dark.html)

---

## Đường ống kiểm soát Autopilot (13 quy tắc Fail-Closed)

`AgentRunner` chỉ được phép **tạo bản nháp** (bị cấm import `outbound` ở tầng kiểm thử kiến trúc). Mọi tin nhắn tự động đều phải đi qua `outbound/domain/gate.py` gồm 13 quy tắc nối tiếp; nếu bất kỳ quy tắc nào chặn, bản nháp rơi về Hộp thư **Learning** cho nhân viên xử lý.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/autopilot-pipeline-light.png" width="100%" alt="Sơ đồ đường ống kiểm soát gửi tự động 13 quy tắc của Atlas.">
</picture>

> Sơ đồ tương tác: [docs/diagrams/autopilot-pipeline.html](docs/diagrams/autopilot-pipeline.html)


### Ai trả lời một lượt tin nhắn vào

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/inbound-turn-light.png" width="100%" alt="Atlas inbound turn decision tree: staff replies when a human is handling or the agent is off, a ticket opens when the customer asks for a person, Shadow mode yields a scored draft, and in Learning mode the bot replies only when the intent is on autopilot and the send gate passes.">
</picture>

> Light: [docs/diagrams/inbound-turn.html](docs/diagrams/inbound-turn.html) · Dark: [docs/diagrams/inbound-turn-dark.html](docs/diagrams/inbound-turn-dark.html)

---

## Quy trình đặt hàng & vòng học

Khi khách muốn mua, bot tra kho và giá, điền phiếu đặt hàng có cấu trúc, mỗi lượt hỏi một trường còn thiếu, rồi giao phiếu đủ thông tin cho nhân viên; bot không bao giờ nói đơn đã được đặt. Đơn đã xác nhận sinh gợi ý thêm/bớt trường (cửa sổ 7 ngày, ≥ 5 đơn, tỉ lệ ≥ 60%), chủ shop duyệt thì phát hành bản `OrderFlow` mới có phiên bản — [ADR-0035](docs/adr/0035-order-flow-and-order-requests.md), [thiết kế 03](docs/design/03-order-flow-and-unified-inbox.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png">
  <img src="https://cdn.jsdelivr.net/gh/ziu222/assistance-chatbot@main/docs/assets/order-flow-light.png" width="100%" alt="Atlas order flow: order intent, stock check, order request filled one field at a time, staff ticket when ready, staff confirmation, then field suggestions approved by the owner into a new OrderFlow release.">
</picture>

> Light: [docs/diagrams/order-flow.html](docs/diagrams/order-flow.html) · Dark: [docs/diagrams/order-flow-dark.html](docs/diagrams/order-flow-dark.html)

---

## Đánh giá AI & Bộ dữ liệu kiểm thử (Evals & Test Datasets)

Xem tài liệu đầy đủ tại **[docs/evals/README.md](docs/evals/README.md)** và hướng dẫn chạy tại **[04 — Running Evals](docs/guides/04-running-evals.md)**:

| Bộ dữ liệu (`backend/evals/`) | Quy mô | Mục đích |
|---|---|---|
| **Sim-Shop Benchmark** (`sim_shop/tasks.json`) | **545 tasks** · **23 nhóm tình huống** | Đo grounding, chống bịa giá, tuân thủ chính sách, chống prompt injection, tiếng Việt khẩu ngữ, đa ý định, ca biên đặt hàng và độ chính xác handoff. |
| **Cửa hàng giả lập đa ngành** (`sim_shop/shops/`) | **12 shop** · **4 ngành hàng** | Mỹ phẩm (`beauty_*`), Thời trang (`fashion_*`), Gia dụng (`home_*`), Công nghệ (`tech_*`) kèm `catalog.csv`, `faq.json`, `policy.md`, `orders.json`. |
| **Chân dung khách hàng** (`sim_shop/personas.json`) | **8 personas** | Giả lập nhiều phong cách nhắn tin tiếng Việt thực tế. |
| **Bộ vàng LLM Judge** (`judge/golden.json`) | **32 cặp gán nhãn** | Hiệu chuẩn độ đồng thuận của Shadow Judge với đánh giá của con người. |
| **Brand Voice & Handoff Summary** | **8** + **12** ca kiểm thử | Đánh giá trợ lý viết nội dung theo giọng thương hiệu & tóm tắt ticket 3 dòng. |
| **Cổng chặn hồi quy CI** (`baseline.json`) | Chạy trên mọi PR (`--fake`) | Kiểm tra Wilson 95% CI, kiểm định McNemar theo cặp (`compare_runs.py`), token/chi phí và độ trễ p95. |

---

## Cấu trúc thư mục & Chỉ mục tài liệu

Bắt đầu từ **[Cổng Tài Liệu Tổng (docs/README.md)](docs/README.md)**:

| Tầng tài liệu | Liên kết | Nội dung chính |
|---|---|---|
| **Design Specs** | [docs/design/README.md](docs/design/README.md) | 6 bản thiết kế chi tiết (`01` Webchat → `02` Agent → `03` Đơn hàng & Đa kênh → `04` Shadow → `05` Learning → `06` Autopilot) |
| **Key ADRs** | [docs/adr/README.md](docs/adr/README.md) | 22 quyết định kiến trúc (`ADR-0008` – `ADR-0039`) phân thành 5 nhóm chủ đề |
| **Hướng dẫn module hóa** | [docs/guides/README.md](docs/guides/README.md) | [01 Luồng E2E](docs/guides/01-test-pipeline.md) · [02 Dev Local](docs/guides/02-local-development.md) · [03 Tích hợp Kênh](docs/guides/03-channel-integrations.md) · [04 Chạy Evals](docs/guides/04-running-evals.md) · [05 Deploy & Release](docs/guides/05-deployment-and-release.md) |
| **Evals & Datasets** | [docs/evals/README.md](docs/evals/README.md) | Phương pháp thống kê, bảng dữ liệu kiểm thử và 13 báo cáo eval |
| **Hướng dẫn nhúng web** | [docs/embed/README.md](docs/embed/README.md) | WordPress, Haravan, Sapo, Shopify, Wix, Webflow, HTML/SPA |
| **Vận hành & Triển khai** | [docs/ops/runbook.md](docs/ops/runbook.md) · [deploy/README.md](deploy/README.md) | [Live Demo $0/tháng](deploy/free-stack/README.md) · [AWS Terraform Blueprint](deploy/aws/README.md) · [Outbox Runbook](docs/runbooks/outbox.md) · [Chính sách bảo mật](SECURITY.md) · [Changelog](CHANGELOG.md) |

---

## Bảo mật, Đóng gói, Phát hành & Triển khai

- **Bảo mật chuỗi cung ứng (tất cả GitHub Actions đều pin full commit SHA):** CodeQL SAST (`python`, `javascript-typescript`), Trivy (`fs`, `config`, container images → SARIF trên tab Security), Gitleaks, `pip-audit`, `npm audit`, và Dependabot hàng tuần.
- **Container Packages (GHCR):** Multi-stage non-root images (`assistance-chatbot-backend` `UID 10001` nhúng sẵn widget; `assistance-chatbot-frontend` trên `nginx-unprivileged:alpine-slim`) kèm **SPDX SBOM** và **SLSA Build Provenance**.
- **Quy trình phát hành SemVer:** Release Drafter + Release Gate (ngân sách `loader.js <= 4 kB` gzip + kiểm `SHA256SUMS.txt`) + tự động xuất bản GitHub Releases khi đẩy tag `vX.Y.Z`.
- **Triển khai tách biệt (`deploy/`):**
  - **Local Full-Stack + Observability:** `docker compose -f deploy/local/compose.prod.yaml -f deploy/local/compose.observability.yaml up --build -d` (Prometheus + Grafana `atlas-overview.json`).
  - **Live Demo `$0/tháng`:** [deploy/free-stack/README.md](deploy/free-stack/README.md) (Vercel + Cloudflare + Render + Supabase PostgreSQL 17 + Upstash Redis).
  - **AWS Production IaC (CI-validated):** [deploy/aws/README.md](deploy/aws/README.md) (Terraform modular: VPC, Multi-AZ RDS/ElastiCache, ECS Fargate, Secrets Manager, GitHub OIDC).

---

## Chạy nhanh trên máy local

Xem chi tiết tại [02 — Local Development & Testing](docs/guides/02-local-development.md) hoặc dùng `Makefile`:

```bash
make dev-infra          # Khởi chạy PostgreSQL 17 (pgvector) + Redis 7
make test               # Chạy toàn bộ test backend (909), frontend (62), widget
make prod-up            # Chạy full stack Docker production-like trên máy local
```
