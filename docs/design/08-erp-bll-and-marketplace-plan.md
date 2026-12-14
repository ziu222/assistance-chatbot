# Thiết kế tổng thể Plan ERP BLL (B1–B7) & Chiến lược tích hợp Shopee / TikTok Shop

- Trạng thái: **B1–B3 đã implement; B4–B7 đang thiết kế (Proposed)**
- Ngày: 2026-12-14
- Liên quan:
  - [02-agent-from-template.md](02-agent-from-template.md) (§11.2 bước 2.13–2.14, §13 nguồn catalog và độ phủ tri thức);
  - [03-order-flow-and-unified-inbox.md](03-order-flow-and-unified-inbox.md) (`OrderFlowConfig`, `marketplace_link`, `ADR-0035`, `ADR-0036`);
  - [06-autopilot.md](06-autopilot.md) (`SendGate`, `AI_SEND_PROVIDERS`, `ADR-0033`, `ADR-0039`);
  - [07-multilingual-and-globalization.md](07-multilingual-and-globalization.md) (`LocalePack`, đơn vị tiền tệ nhỏ nhất ISO-4217, `ADR-0040`).

---

## 1. Bối cảnh và Bài toán

Sau khi hoàn thành lõi AI 6 bước (Webchat → Agent → Order/Multi-Channel → Shadow → Learning → Autopilot → Multilingual), Atlas đang nâng cấp kiến trúc ứng dụng theo mô hình **ERP-Grade Business Logic Layer (BLL)** để:

1. Gom toàn bộ luật nghiệp vụ vào các Domain Value Objects, CQS `CommandHandler` / `QueryHandler`, ma trận RBAC thống nhất và danh mục lỗi `BusinessRuleViolation` (độc lập FastAPI/HTTP).
2. Chuẩn bị sẵn các điểm nối an toàn cho **bài toán đa sàn TMĐT Việt Nam (Shopee & TikTok Shop)** — nơi có khoảng cách rất lớn giữa **API Test Dev (Sandbox)** và **Production**:
   - **Product / Catalog API** xin duyệt dễ, phù hợp làm nền tảng đồng bộ sản phẩm sớm.
   - **Chat / Customer Service API (`v2.sellerchat` trên Shopee, `seller.customer_service` trên TikTok Shop)** bị siết duyệt rất gắt ở Production đối với app bên thứ ba (ISV mới), kèm các luật chống spam đặc thù (chặn tin lặp 24h, chặn link ngoài sàn, xung đột sub-account, single-use refresh token, tự đóng thread).

Do đó, thay vì nhồi việc gọi API sàn vào giữa các phase nghiệp vụ lõi hay bỏ ngỏ không tính tới, bản thiết kế này **lồng thẳng các bất biến nghiệp vụ và ranh giới cổng (ports)** của sàn TMĐT vào tiến trình **B4 → B6**, và tách riêng phần triển khai adapter kênh sàn có điều kiện thành **Phase B7**.

---

## 2. Tổng quan lộ trình ERP BLL (B1 → B7)

| Phase | Tên Phase | Phạm vi BLL & UI chính | Điểm lồng ghép Shopee / TikTok | Trạng thái |
|---|---|---|---|---|
| **B1** | Shared BLL Core | `ActorContext`, CQS `CommandHandler`/`QueryHandler`, `MicroUsdBudget`, RBAC 19 quyền, Frontend `shared/domain/` | Chuẩn hóa sẵn lỗi nghiệp vụ, tiền tệ `minor_unit` và quyền `channel:manage`, `order:fulfill`, `knowledge:manage` | **Đã xong** (`#195`) |
| **B2** | Workspace Readiness & Quick-Setup | `evaluate_workspace_readiness()`, `WorkspaceSnapshot`, `GET /workspace/readiness`, kích hoạt nhanh 1 chạm | Đếm kênh hoạt động, kiểm tra ngân sách FinOps & độ sẵn sàng tri thức trước khi bật AI | **Đã xong** (`#197`) |
| **B3** | Service Desk Workbench & Diagnostics | `evaluate_conversation_diagnostics()`, `ConversationDiagnosticsCard`, bộ lọc Inbox theo hàng đợi/đơn | Chuẩn hóa `reply_window_status` (`unlimited` / `open` / `expiring_soon` / `expired`) & 1 nguyên nhân gốc trên từng hội thoại | **Đã xong** (`#198`) |
| **B4** | Conversational OMS Lite | CQS Commands cho `order_requests`, khóa snapshot giá/tiền tệ/nguồn tại thời điểm chốt, audit log | Lưu snapshot nguồn (`catalog_source`, `external_id`, `catalog_synced_at`), tách trạng thái `redirected_external` cho `marketplace_link` | **Kế hoạch** |
| **B5** | Knowledge MDM & Policy Schedule | Tách module MDM Kho tri thức, `SourceOwnershipRule`, `CatalogSourceHealth`, mẫu 6 chủ đề, preset giờ mở cửa | **Tâm điểm Catalog API Sandbox → Live:** `MarketplaceCatalogAdapter` (`env=sandbox\|live`), distributed refresh lock, chỉ lấy giá bán | **Kế hoạch** |
| **B6** | AI Trust Center & Channel Governance | Giao diện Thang tin cậy 4 cấp, thanh ngân sách FinOps, Expert Diagnostics Drawer, `ADR-0041` | `ChannelAutopilotCap` (ghìm sàn ở tối đa `Learning`), bổ sung guard chống link ngoài sàn & chống lặp tin 24h vào `SendGate` / Diagnostics | **Kế hoạch** |
| **B7** | Marketplace & Aggregator Adapters *(Tùy chọn)* | Nối kênh Chat Shopee / TikTok qua **Direct (In-House / Approved ISV)** hoặc **Aggregator Bridge (Pancake)** | Webhook HMAC verification, idempotency, rate-limit `429` backoff, checklist thoát Sandbox lên Live | **Đề xuất mới** |

---

## 3. Bốn bất biến kiến trúc xuyên suốt Plan BLL

1. **Tách biệt Catalog Sync và Chat API:** Đồng bộ sản phẩm từ Shopee/TikTok đi qua `knowledge` (B5) và hoạt động độc lập, không bị chặn bởi việc app có được duyệt quyền Chat API hay chưa.
2. **Domain thuần, không phụ thuộc SDK hay môi trường sàn:** Mọi quy tắc kiểm tra sở hữu nguồn (`SourceOwnershipRule`), snapshot giá chốt đơn (`OrderSnapshot`), trần tự động hóa theo kênh (`ChannelAutopilotCap`), và điều kiện gửi (`SendGate`) phải là **hàm thuần** nằm ở tầng `domain/` để test không cần mạng hoặc Sandbox thật.
3. **Cô lập môi trường `sandbox` vs `live` bằng cấu hình, không bằng nhánh code:** Adapter kết nối sàn dùng chung một hợp đồng (Contract); khác biệt giữa Sandbox và Live chỉ nằm ở cấu hình kết nối (`base_url`, `credentials_ref`, `env`), và toàn bộ payload thật chụp từ Sandbox được dùng làm **golden fixtures** cho contract test trong CI.
4. **Fail-Closed khi tự động gửi, Fail-Open về hàng đợi nhân viên:** Mọi lỗi từ kênh sàn (`auth_expired`, `429`, `duplicate_reply_24h`, `disallowed_external_link`) không bao giờ được làm mất tin khách hoặc để bot đoán bừa — nháp vẫn được lưu để nhân viên xử lý ở Inbox B3.

---

## 4. Thiết kế chi tiết từng Phase (B4 → B7)

### Phase B4 · Conversational OMS Lite (`orders`)

#### 4.1. Mục tiêu BLL
Chuyển toàn bộ thao tác xử lý phiếu đặt hàng từ script DB rải rác trong `staff_actions.py` sang kiến trúc CQS chuẩn B1 (`CommandHandler` / `QueryHandler`), kiểm soát chặt bằng RBAC (`Capability.ORDER_READ`, `Capability.ORDER_FULFILL`, `Capability.ORDER_CONFIGURE_FLOW`) và khóa bất biến tài chính tại thời điểm chốt đơn.

#### 4.2. Commands, Queries & State Machine
- **Commands:**
  - `UpdateOrderDraftFieldsCommand(order_id, items, customer_fields, expected_version)`
  - `ConfirmOrderCommand(order_id, payment_method, staff_note, expected_version)`
  - `RedirectExternalOrderCommand(order_id, external_url, marketplace_provider, expected_version)`
  - `CancelOrderCommand(order_id, reason_code, expected_version)`
- **Queries:**
  - `ListOrdersQuery(statuses, channel, destination, cursor)` (che SĐT ở danh sách)
  - `GetOrderDetailQuery(order_id)` (trả đầy đủ SĐT + audit timeline)

```text
collecting ──(đủ required_fields)──▶ ready
collecting / ready ──(ConfirmOrderCommand, destination != marketplace_link)──▶ confirmed (khóa giá + nguồn)
collecting / ready ──(RedirectExternalOrderCommand, destination == marketplace_link)──▶ redirected_external
collecting / ready ──(CancelOrderCommand)──▶ cancelled
collecting / ready ──(quá 72h TTL)──▶ expired
```

#### 4.3. Điểm lồng ghép nghiệp vụ Shopee / TikTok trong B4
- **Price, Currency & Source Snapshot:** Khi `ConfirmOrderCommand` chạy dưới khóa `FOR UPDATE`, mỗi dòng item được đóng băng kèm:
  - `unit_price_minor` (int64 theo `tenant.currency` — chuẩn ISO-4217),
  - `catalog_source` (`manual` | `csv` | `sheets` | `shopee` | `tiktok`),
  - `external_id`, `catalog_synced_at`, `stale_at_confirm: bool`.
  - *Rule kiểm tra:* Nếu `OrderFlowConfig` bật chế độ strict hoặc item từ nguồn sàn đã bị ẩn (`active = false`) hay quá hạn sync (> 24h), trả cảnh báo/chặn `BusinessRuleViolation("catalog_item_stale_or_inactive")` trừ khi nhân viên xác nhận ghi đè giá tay (`staff_edited`).
- **Tách `redirected_external` cho `marketplace_link`:**
  - Khi shop dùng `OrderFlowConfig.destination == "marketplace_link"` (tư vấn qua Messenger/Zalo/Webchat rồi đẩy link sang Shopee/TikTok chốt đơn), phiếu đóng ở trạng thái `redirected_external` thay vì `confirmed`.
  - Lợi ích: `WorkspaceSnapshot.pending_orders` (B2) và báo cáo doanh thu OMS Lite không bị tính trùng với đơn thanh toán thật trên sàn.

#### 4.4. Tiêu chí nghiệm thu B4
- Confirm 2 lần hoặc sai `expected_version` trả `409 version_conflict` (`ResourceConflictError`).
- Nhân viên thiếu `order:fulfill` bị chặn `403`.
- Unit test chứng minh đổi giá trong `catalog_items` sau khi đơn đã `confirmed` **không** làm thay đổi snapshot đơn đã chốt.
- Đơn `marketplace_link` chuyển sang `redirected_external` và không làm phình `pending_orders`.

---

### Phase B5 · Knowledge MDM, Catalog Sources & Policy Schedule (`knowledge` + `conversation_policy`)

#### 4.1 (B5). Mục tiêu BLL
Biến `knowledge` từ CRUD đơn giản thành phân hệ **Master Data Management (MDM)**: quản trị vòng đời dữ liệu sản phẩm từ nhiều nguồn (`manual`, `csv`, `sheets`, `shopee`, `tiktok`), bổ sung 6 mẫu tri thức nhanh, preset lịch làm việc và Live Policy Simulator.

#### 4.2 (B5). Tách lớp nghiệp vụ MDM & Tích hợp Catalog API (Sandbox → Live)
1. **Quy tắc quyền sở hữu nguồn (`SourceOwnershipRule` — hàm thuần):**
   - Mỗi sản phẩm được định danh bởi `(tenant_id, source, external_id)`.
   - **Bất biến:** Sản phẩm có `source in ("sheets", "shopee", "tiktok")` thuộc quyền quản trị của nguồn gốc (**read-only trên Atlas** đối với `name`, `price`, `variants`, `active`).
   - Mọi `UpdateCatalogItemCommand` nhắm vào bản ghi thuộc nguồn ngoài phải ném `BusinessRuleViolation("source_managed_item", details=[source])` — ngăn nhân viên sửa giá trên Atlas rồi bị lần sync sau ghi đè.
2. **Mô hình sức khỏe nguồn đồng bộ (`CatalogSourceHealth`):**
   - Mở rộng bảng `catalog_sources` / Read-Model với trạng thái tường minh:
     - `healthy`: sync gần nhất thành công và chưa quá `CATALOG_MAX_AGE_HOURS` (24h).
     - `stale`: lần sync thành công cuối đã quá 24h (liên thông trực tiếp với cờ `stale_catalog` trong `outbound/domain/channels.py`).
     - `auth_expired`: access/refresh token bị sàn từ chối hoặc hết hạn (ví dụ `refresh_token` 30 ngày của Shopee đã quá hạn hoặc shop thu hồi quyền).
     - `rate_limited`: chạm ngưỡng `429` từ sàn, đang trong cửa sổ backoff (`retry_after`).
     - `misconfigured`: thiếu/sai credential hoặc `env` không khớp.
   - Bổ sung blocker/warning nhẹ vào `WorkspaceReadiness` (B2) nếu kênh catalog chính rơi vào `auth_expired`.
3. **Hợp đồng `MarketplaceCatalogAdapter` (Port cho Shopee & TikTok Sandbox/Live):**
   - Khai báo config kết nối (lưu mã hóa qua `Fernet`, không bao giờ trả secret ra API):
     - `provider`: `"shopee" | "tiktok"`
     - `env`: `"sandbox" | "live"` (chọn base URL: `openplatform.sandbox.test-stable.shopee.sg` vs `partner.shopeemobile.com`, v.v.)
     - `auth_mode`: `"in_house" | "partner" | "aggregator"`
     - `shop_id` / `shop_cipher`, `token_expires_at`, `refresh_expires_at`.
   - **Cơ chế chống Race Condition Token (bắt buộc cho Shopee):**
     - Vì `refresh_token` của Shopee là **single-use** (30 ngày) và `access_token` chỉ sống **4 giờ**, worker sync và API manual sync (`POST /catalog/sources/{id}/sync`) **bắt buộc** đi qua một `TokenRefreshCoordinator` dùng khóa hàng DB (`SELECT ... FOR UPDATE` trên `catalog_sources` / `channel_connections`) trước khi gọi endpoint refresh.
     - Kiểm tra lệch đồng hồ (`timestamp`) và ký `HMAC-SHA256` đúng công thức từng sàn (Shopee: `partner_id + path + timestamp + access_token + shop_id`; TikTok v2: sorted query params + raw JSON body bọc `app_secret`).
   - **Chuẩn hóa dữ liệu an toàn:**
     - Toàn bộ payload trả về từ API Shopee/TikTok đi qua adapter mapper về `ParsedItem` → [`normalize()`](file:///C:/Users/Nghia/orca/workspaces/atlas/parrotfish/backend/src/app/modules/knowledge/domain/catalog_source.py#L59).
     - Luôn lấy **giá bán thực tế** (`current_price` / `sale_price`), bỏ qua giá gốc (`original_price`), chuyển sang `minor_unit` theo `tenant.currency`.
     - Chụp JSON response thực tế từ API Test Dev (Shopee Sandbox v2 & TikTok Full/Core Function Sandbox) lưu làm fixture cho contract test offline trong CI (cấm gọi mạng thật trong CI).
4. **6-Topic Quick-Fill & Policy Schedule Presets:**
   - `ApplyKnowledgeTemplatesCommand`: điền nhanh 6 chủ đề (`hours`, `shipping`, `payment`, `returns`, `warranty`, `promo`) theo `LocalePack` hiện tại.
   - `ApplySchedulePresetCommand` + `SimulatePolicyQuery`: preset giờ hành chính / cuối tuần / ngoài giờ và mô phỏng quyết định `PolicyStage` theo thời điểm giả lập.

#### 4.3 (B5). Tiêu chí nghiệm thu B5
- Unit test `SourceOwnershipRule`: sửa tay SKU có `source="shopee"` bị chặn `422 source_managed_item`.
- Unit test `TokenRefreshCoordinator`: 2 coroutine gọi refresh cùng lúc với token sắp hết hạn chỉ thực hiện **đúng 1** HTTP call refresh tới mock server.
- Contract test Shopee & TikTok Product API dùng JSON chụp từ Sandbox chạy xanh 100% offline.

---

### Phase B6 · AI Trust Center & Channel-Aware Governance (`shadow` + `learning` + `outbound` + `ADR-0041`)

#### 5.1. Mục tiêu BLL
Hợp nhất cấu hình Thang tin cậy 4 cấp (Manual → Shadow → Learning → Autopilot), giám sát ngân sách FinOps (`MicroUsdBudget`), Expert Diagnostics Drawer và chuẩn hóa toàn bộ luật bảo vệ kênh (bao gồm kênh sàn) vào `SendGate` + `ConversationDiagnostics` + `ADR-0041`.

#### 5.2. Bổ sung BLL cho Channel Governance & Diagnostics
1. **Trần chế độ theo kênh (`ChannelAutopilotCap`):**
   - Trong [`gate.py`](file:///C:/Users/Nghia/orca/workspaces/atlas/parrotfish/backend/src/app/modules/outbound/domain/gate.py#L14), hiện chỉ `AI_SEND_PROVIDERS = {"webchat", "messenger", "zalo_oa"}` được Autopilot tự gửi.
   - Ở B6, nâng cấp thành chính sách cấu hình rõ ràng trong Domain:
     - `webchat`, `messenger`, `zalo_oa`: tối đa `autopilot` (nếu đạt Readiness Gate theo `(intent, locale)`).
     - Kênh sàn (`shopee`, `tiktok`, hoặc qua aggregator `pancake_*`): mặc định **trần tối đa = `learning`** (`max_mode = "learning"`). Nghĩa là AI vẫn chạy Shadow/Learning để viết nháp + trích dẫn sản phẩm cho nhân viên duyệt 1 chạm, nhưng `send_decision()` chặn tự gửi với lý do `"channel_capped_to_learning"` — bảo vệ shop khỏi rủi ro bị sàn khóa tính năng chat vì auto-reply trái chính sách.
     - Chỉ mở `autopilot` cho kênh sàn khi vừa có adapter chính thức được duyệt, vừa có opt-in tường minh ở tầng tenant (`allow_marketplace_autopilot = true` thuộc quyền `Capability.AUTOPILOT_PROMOTE` của `owner`).
2. **Luật tuân thủ nội dung kênh sàn (`channels.py`):**
   - Mở rộng [`ChannelCapabilities`](file:///C:/Users/Nghia/orca/workspaces/atlas/parrotfish/backend/src/app/modules/outbound/domain/channels.py#L28) và `check_channel_send()` với 2 kiểm tra thuần (dùng được cho cả kênh gửi tự động lẫn cảnh báo nhân viên ở Inbox):
     - `allowed_link_domains: tuple[str, ...] | None`: Nếu kênh là Shopee/TikTok, phát hiện URL ngoài danh sách domain sàn (ví dụ link website ngoài, Zalo/SĐT điều hướng giao dịch) → chặn/cảnh báo `disallowed_external_link`.
     - `dedup_window: timedelta | None`: Với Shopee (`dedup_window = 24h`), kiểm tra hash nội dung tin nhắn gửi tới cùng buyer trong 24h gần nhất; nếu trùng nguyên văn → chặn/cảnh báo `duplicate_reply_24h` (tránh lỗi `error_business` từ Shopee Open Platform).
3. **Đồng bộ `ConversationDiagnostics` (B3) & Expert Drawer (B6):**
   - Mở rộng `ConversationReasonCode` trong [`diagnostics.py`](file:///C:/Users/Nghia/orca/workspaces/atlas/parrotfish/backend/src/app/modules/inbox/domain/diagnostics.py#L19) thêm các mã chuẩn hóa:
     - `channel_capped_to_learning` (kênh sàn bị ghìm ở Learning để tuân thủ chính sách sàn)
     - `provider_auth_expired` (OAuth token kênh/sàn hết hạn)
     - `marketplace_link_restricted` (nháp có link ngoài sàn)
     - `duplicate_reply_24h` (trùng nội dung 24h của Shopee)
   - Hiển thị rõ trong `ConversationDiagnosticsCard` và Expert Drawer trên Trust Center để vận hành biết chính xác nút thắt nằm ở AI, Ngân sách (`MicroUsdBudget`), hay Chính sách sàn.
4. **ADR-0041 (ERP BLL & Channel-Bounded AI Governance):**
   - Ghi lại quyết định kiến trúc về CQS + RBAC 19 quyền + tách biệt `CatalogSync` khỏi `ChatSend` + `ChannelAutopilotCap`.

---

### Phase B7 · Marketplace & Aggregator Channel Adapters (`integration` + `outbound` — Gated Phase)

> **Nguyên tắc kích hoạt Phase B7:** Chỉ triển khai phần gửi/nhận tin nhắn trực tiếp của sàn khi đã xác định rõ **kênh đi Production** (Direct App được duyệt hoặc đi qua Aggregator). Không chặn B4–B6.

#### 6.1. Hai lựa chọn Adapter song song dưới cùng 1 Port

| Đường tích hợp | `provider` code | Điều kiện áp dụng | Luồng Inbound (Webhook) | Luồng Outbound (Delivery) |
|---|---|---|---|---|
| **Path 1 · Direct Official API** *(Shopee In-House / TikTok Approved CS)* | `shopee`, `tiktok` | Brand/Shop đủ chuẩn In-House (Shopee Mall/Preferred) hoặc app ISV đã được cấp scope `v2.sellerchat` / `seller.customer_service` | Endpoint `/webhooks/shopee`, `/webhooks/tiktok`; verify HMAC trên **raw bytes** (TikTok: `app_key + raw_body`); trả `200 OK` ngay + dedup theo `tts_notification_id` / `msg_id` | Gửi qua `DeliveryWorker`, bắt `error_business` (lặp nội dung), `shop_bound_subaccount` (Shopee bật Chat Distribution), và `429` backoff |
| **Path 2 · Aggregator Bridge** *(Pancake Public API — tùy chọn VN)* | `pancake_shopee`, `pancake_tiktok` | SaaS bán cho nhiều shop nhỏ/vừa tại VN chưa xin được scope CS trực tiếp từ sàn | Endpoint `/webhooks/pancake` nhận event `messaging` / `conversation` kèm `platform`, `page_id`, `conversation_id` | Gửi `POST /pages/{page_id}/conversations/{conversation_id}/messages` (`action: "reply_inbox"`) bằng `page_access_token` mã hóa |

#### 6.2. Mapping vào kiến trúc `integration` & `outbound` hiện có
- Cả 2 đường đều chuẩn hóa đầu vào về `NormalizedChannelEvent` (giống `messenger.py` và `zalo.py` trong `integration/domain/`), nên toàn bộ phần sau (`customer`, `conversation`, `agent_runtime`, `inbox`, `orders`) **không thay đổi một dòng nào**.
- Kết nối kênh lưu trong `channel_connections` với `config` tách rõ `env: "sandbox" | "live"`, token mã hóa Fernet ở `credentials_encrypted` (không bao giờ trả raw secret qua HTTP API).

#### 6.3. Checklist bắt buộc khi chuyển từ Test Dev (Sandbox) lên Production (Live)
1. **Dữ liệu bẩn:** Đã chạy eval đối chiếu bộ `sim_shop` (`shopee_like`, `tiktok_like`) bên cạnh fixture Sandbox sạch để bảo đảm `validate_draft` không bịa giá gốc / khuyến mãi ảo.
2. **Token & Sub-account:** `TokenRefreshCoordinator` vượt qua test concurrency; đã kiểm tra shop đích có bật Shopee **Chat Distribution** trên Sub-account hay không.
3. **Webhook & Idempotency:** Xác thực chữ ký trên raw body stream (trước khi parse JSON), trả HTTP `200` < 5s (tránh TikTok retry 72h / Pancake ngắt webhook), xử lý trùng event idempotent.
4. **An toàn vận hành:** Bật kênh sàn mới ở chế độ **Shadow / Learning** ít nhất 1 chu kỳ đánh giá trước khi cân nhắc mở bất kỳ intent nào, luôn giữ `disallowed_external_link` và `duplicate_reply_24h` bật trong `channels.py`.

---

## 5. Thứ tự thực thi khuyến nghị

```text
[Đã xong] B1 (BLL Core) ─▶ B2 (Readiness) ─▶ B3 (Service Desk & Diagnostics)
                                                       │
     ┌─────────────────────────────────────────────────┘
     ▼
[Tiếp theo] B4 (OMS Lite: Order CQS + Price/Source Snapshot + redirected_external)
     │
     ▼
[Kế tiếp]   B5 (Knowledge MDM + SourceOwnershipRule + Shopee/TikTok Catalog Sandbox/Live Adapter)
     │
     ▼
[Hoàn thiện] B6 (AI Trust Center + ChannelAutopilotCap + Link/Dedup Compliance + ADR-0041)
     │
     ▼
[Mở rộng]   B7 (Chat Channel Adapters: Direct In-House/ISV hoặc Pancake Bridge khi chốt đường Live)
```
