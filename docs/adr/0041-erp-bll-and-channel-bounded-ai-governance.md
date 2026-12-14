# ADR-0041: Lớp nghiệp vụ ERP (BLL), phân quyền 19 Capability, tách Catalog Sync khỏi Chat Send và quản trị Autopilot theo trần kênh

- Status: accepted (xem chi tiết tại `docs/design/08-erp-bll-and-marketplace-plan.md`)
- Date: 2026-12-14

## Context

Khi mở rộng Atlas từ công cụ inbox đa kênh (Webchat, Messenger, Zalo OA) sang nền tảng ERP vận hành cho shop TMĐT đa sàn (Shopee, TikTok Shop) trong chuỗi Phase B1–B6:

1. **Ranh giới quyền và ca nghiệp vụ cần tường minh hơn bộ 3 role thô:** các thao tác nhạy cảm như kích hoạt Autopilot, opt-in Autopilot cho kênh sàn, cấu hình luồng đơn hàng, sửa catalog MDM hay xóa PII cần kiểm soát chính xác theo ma trận 19 quyền (`Capability`) và chuẩn Command/Query (`ActorContext` + Unit of Work), thay vì chỉ kiểm tra vai trò rải rác ở HTTP handler.
2. **Rủi ro chính sách khi tích hợp sàn TMĐT (`Shopee`, `TikTok Shop`):**
   - Đồng bộ danh mục sản phẩm (`Product API`) cần phân tách hoàn toàn khỏi gửi/nhận tin nhắn chat (`ChatSend`), vì Shopee/TikTok dễ cấp quyền In-house/Partner cho Product Sync trước, còn scope `sellerchat` / CS cần thẩm định lâu hơn hoặc đi qua Aggregator (ví dụ Pancake).
   - Nhiều sàn phạt nặng hoặc khóa chat nếu shop gửi link điều hướng giao dịch ra ngoài hệ sinh thái, hoặc gửi trùng nguyên văn nội dung tới cùng người mua trong 24 giờ (`error_business` của Shopee).
   - Tự động trả lời (`Autopilot`) trên kênh sàn mang rủi ro tuân thủ cao hơn nhiều so với Webchat/Messenger/Zalo OA.
3. **Vận hành cần biết chính xác nút thắt tự động hóa:** khi bot không tự gửi ở Inbox hoặc Trust Center, nhân viên và chủ shop cần biết ngay lý do nằm ở cấu hình AI, ngân sách FinOps (`MicroUsdBudget`), hay chính sách bảo vệ kênh/sàn.

## Decision

1. **Chuẩn hóa ERP BLL theo CQS + Ma trận 19 `Capability` (`shared/domain/rbac.py`):**
   - Mọi ca nghiệp vụ quan trọng trên 6 phân hệ (`inbox/customer`, `orders`, `knowledge`, `conversation_policy`, `outbound`, `agent_management`) đi qua Application Handler nhận `ActorContext` và kiểm tra quyền chi tiết theo 19 `Capability` (`Role.STAFF`, `Role.ADMIN`, `Role.OWNER`).
   - Mã lỗi nghiệp vụ chuẩn hóa bằng `BusinessError` + Error Catalog tập trung (`frontend/src/shared/domain/errors.ts`), không lộ mã nội bộ.
   - Ngân sách LLM kiểm soát tập trung bằng kiểu giá trị thuần `MicroUsdBudget`.

2. **Tách biệt hoàn toàn `CatalogSync` (B5) khỏi `ChatSend` (B7):**
   - **Knowledge MDM (`SourceOwnershipRule`):** sản phẩm đồng bộ từ sàn (`shopee`, `tiktok`) hoặc Google Sheets được đánh dấu `editable = false`; mọi cập nhật phải thực hiện tại nguồn gốc và đồng bộ lại (chặn ghi đè cục bộ với `409 source_managed_item`).
   - Lưu trữ credentials sàn bằng mã hóa Fernet (`CATALOG_CREDENTIALS_KEY`, ghi-chỉ) và tuần tự hóa refresh token qua `TokenRefreshCoordinator` (`SELECT ... FOR UPDATE`), hoàn toàn độc lập với vòng đời `channel_connections` chat.

3. **Trần tự động hóa theo kênh (`ChannelAutopilotCap`) trong `SendGate`:**
   - `webchat`, `messenger`, `zalo_oa`: tối đa `autopilot` khi đạt đủ Readiness Gate theo `(intent, locale)` và mọi rule của `send_decision()`.
   - Kênh sàn (`shopee`, `tiktok`, `pancake_shopee`, `pancake_tiktok`): mặc định **trần tối đa = `learning`** (`channel_capped_to_learning`). AI vẫn tạo bản nháp và trích dẫn sản phẩm để nhân viên duyệt 1 chạm ở Inbox, nhưng `send_decision()` và `send_ai_reply()` từ chối tự gửi tự động.
   - Chỉ mở khóa `autopilot` cho kênh sàn khi **đồng thời** thỏa 2 điều kiện: (a) adapter gửi chat chính thức đã sẵn sàng (`marketplace_adapter_ready = True`), và (b) **Owner** (`Capability.AUTOPILOT_PROMOTE`) bật opt-in tường minh `allow_marketplace_autopilot = true` trong `tenant_ai_settings`.

4. **Luật tuân thủ nội dung kênh (`ChannelCapabilities` + `check_channel_send`) & `ConversationDiagnostics`:**
   - Bổ sung `allowed_link_domains` (chặn URL ngoài allowlist domain sàn / link điều hướng `zalo.me`, `t.me`, `fb.me`, `m.me` với mã `disallowed_external_link`) và `dedup_window = 24h` cho Shopee (`duplicate_reply_24h`), dùng chung cho cả `send_ai_reply` lẫn `SendStaffMessage` ở Inbox.
   - Đồng bộ các mã chẩn đoán mới (`channel_capped_to_learning`, `provider_auth_expired`, `marketplace_link_restricted`, `duplicate_reply_24h`) và phân loại nút thắt (`none | ai | budget | channel_policy`) vào `evaluate_conversation_diagnostics()` và Expert Diagnostics Drawer.

## Alternatives considered

- **Dùng chung danh sách `AI_SEND_PROVIDERS` nhị phân như trước đây:** Không thể phân biệt kênh chưa có adapter với kênh sàn cố tình ghìm ở `Learning` để bảo vệ chính sách, và dễ vô tình mở Autopilot ngay khi thêm adapter B7.
- **Gộp OAuth token đồng bộ catalog và token gửi tin chat làm một bảng duy nhất:** Gây khóa chéo giữa luồng đồng bộ sản phẩm (chạy nền) và luồng trả lời khách (thời gian thực), khó hỗ trợ mô hình Hybrid (Catalog trực tiếp qua Shopee/TikTok Open Platform + Chat qua Aggregator).
- **Kiểm link ngoài và trùng lặp 24h ở tầng worker gửi đi sau khi đã ghi tin nhắn:** Làm bản ghi tin nhắn bị ghi vào lịch sử hội thoại trước khi sàn từ chối; đưa kiểm tra thuần vào `channels.py` giúp chặn trước khi ghi DB cho cả bot lẫn nhân viên.

## Consequences

- Không thể vô tình gửi tin tự động lên Shopee/TikTok trước khi có adapter chính thức và chữ ký opt-in của Owner (`Capability.AUTOPILOT_PROMOTE`).
- Nhân viên trả lời thủ công từ Inbox trên kênh sàn cũng nhận được cảnh báo/chặn tức thì (`409 disallowed_external_link` / `duplicate_reply_24h`) trước khi đụng giới hạn phạt của sàn.
- Phase B7 có thể triển khai adapter Direct Official (`shopee`, `tiktok`) hoặc Aggregator Bridge (`pancake_shopee`, `pancake_tiktok`) phía sau `NormalizedChannelEvent` mà không cần sửa lại luật governance trong `SendGate` hay `ConversationDiagnostics`.

## Conditions to revisit

- Khi có shop cần allowlist tên miền website riêng được sàn cho phép chèn trong Shopee Mall Official Chat ⇒ chuyển `allowed_link_domains` thành cấu hình kết hợp từ mặc định sàn + danh sách domain xác minh của tenant.
- Khi có kênh ngoài sàn áp dụng cửa sổ chống lặp khác 24h ⇒ khai báo trực tiếp `dedup_window` trong `CHANNEL_CAPABILITIES`.
