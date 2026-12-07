# ADR-0040: Kiến trúc đa ngôn ngữ theo gói khai báo (`LocalePack`), đa tiền tệ và hạ cấp an toàn theo ngôn ngữ

- Status: proposed (xem thiết kế chi tiết tại `docs/design/07-multilingual-and-globalization.md`)
- Date: 2026-12-07

## Context

Atlas ban đầu được tối ưu sâu cho các shop thương mại điện tử tiếng Việt bán bằng VND:

1. **Các chốt chặn xác định bằng code thuần đang khóa cứng một ngôn ngữ:** cổng rule không tốn LLM (`agent_runtime/rules.py`), bộ phát hiện tự chốt đơn `claims_order_placed` (`orders/domain/order_flow.py`, thực thi ADR-0035), bộ tách số tiền `extract_amounts` (`shared/domain/text.py`), và bộ tách số điện thoại `extract_phone` đều viết cứng từ khóa, regex và quy ước dấu phân cách của tiếng Việt / VND.
2. **Một shop thực tế phục vụ nhiều ngôn ngữ cùng lúc:** một cửa hàng tại Việt Nam có thể nhận cả khách nội địa nhắn tiếng Việt lẫn khách nước ngoài nhắn tiếng Anh, Nhật, Hàn, Thái trên cùng một kênh Webchat hoặc Messenger; ngược lại, một chủ shop quốc tế cần vận hành toàn bộ kho tri thức, tiền tệ (`USD`, `THB`, `JPY`…) và màn hình quản trị bằng ngôn ngữ của họ.
3. **Mở rộng ngôn ngữ không được phép làm yếu các bất biến cốt lõi:** không phá bộ nhớ đệm đầu prompt (ADR-0028), không để LLM tự quy đổi tỉ giá gây sai lệch giá bán, không làm phình `loader.js` của widget (ADR-0017), và không cho Autopilot tự gửi ở ngôn ngữ chưa được kiểm định (ADR-0033, ADR-0039).

## Decision

1. **Tách ba tầng ngôn ngữ độc lập bằng mã chuẩn BCP-47 và tiền tệ ISO-4217:**
   - **Cấp Tenant (`tenants`):** `default_locale` (mặc định `'vi'`), `supported_locales` (`text[]`), `autopilot_locales` (`text[]`), và `currency` (`'VND'`, `'USD'`, `'THB'`, `'JPY'`…). Giá lưu dạng số nguyên đơn vị nhỏ nhất (`amount_minor`) theo bảng `CURRENCY_SPECS[currency]`.
   - **Cấp Nhân viên (`users`):** `ui_locale` riêng cho từng tài khoản nhân viên trong cùng một shop.
   - **Cấp Hội thoại (`conversations`):** `locale` bám theo ngôn ngữ thực tế khách đang nhắn, có cơ chế chống nhấp nháy (hysteresis) cho các tin quá ngắn (`"OK"`, `"XL"`, mã SKU, số điện thoại).

2. **Lõi không nhánh ngôn ngữ — gói ngôn ngữ khai báo (`LocalePack` Registry):**
   - Lõi `agent_runtime`, `conversation_policy`, `orders` và `outbound` không chứa `if locale == ...` hay hằng số chuỗi theo từng thứ tiếng.
   - Mọi quy tắc theo ngôn ngữ (từ chào hỏi/cảm ơn, cụm từ xin gặp người, câu trả lời mẫu, regex `order_claim_patterns`, nhãn trường `OrderFlow`, đơn vị/hậu tố tiền tệ) được khai báo trong các file tĩnh `shared/domain/locales/<locale>.toml`, nạp và biên dịch regex một lần khi khởi động tiến trình (giữ tầng `domain/` thuần, không I/O lúc chạy). Thêm ngôn ngữ thứ *N* chỉ cần thêm một file `.toml` và bộ ca eval tương ứng.

3. **Một khối System + Knowledge cố định giữ 100% Prompt Cache (ADR-0028), đa ngôn ngữ ở phần đuôi động:**
   - Không nhân bản system prompt hay yêu cầu chủ shop phải dịch đôi toàn bộ FAQ/tài liệu ngay từ đầu. Khối `<knowledge>` giữ nguyên theo ngôn ngữ gốc để mọi lượt gọi dùng chung prefix cache.
   - Phần đuôi động gắn thẻ `<reply_policy locale="..." catalog_locale="..." currency="..." convert_currency="false" />`: yêu cầu model trả lời đúng ngôn ngữ hội thoại, dịch từ khóa sang `catalog_locale` khi gọi `search_products`, và **cấm tuyệt đối tự quy đổi tỉ giá**.
   - Các thông điệp bắt buộc gửi nguyên văn (`PolicyConfig`, `confirm_text`, `payment_text`) dùng kiểu `LocalizedText` (`dict[str, str]`, tương thích ngược với chuỗi đơn cũ) kèm hàm thuần fallback về `tenant.default_locale`.

4. **Tìm kiếm xuyên ngôn ngữ và phân loại chịu lỗi (Circuit Breaker Fallback):**
   - Tìm kiếm catalog hỗ trợ kết hợp `pg_trgm` (bắt chính xác SKU, tên riêng) với truy vấn đã dịch và tùy chọn `pgvector` đa ngôn ngữ (`bge-m3`). Khi nhánh vector tắt, quá thời gian hoặc lỗi, hệ thống tự rơi về `pg_trgm` mà không làm hỏng lượt chạy.
   - Bộ phân loại ý định local (ONNX INT8 đa ngôn ngữ như `mDeBERTa-v3-base`) chỉ định tuyến khi độ tự tin đạt ngưỡng (`>= 0.85`); dưới ngưỡng hoặc khi sidecar/runtime gặp sự cố thì tự rơi về bước `classify` qua LLM như hiện tại.

5. **Autopilot khóa theo cặp `(intent, locale)` và hạ cấp an toàn (Fail-Closed sang Learning):**
   - `send_decision` trong `outbound` kiểm thêm điều kiện `conversation.locale in tenant.autopilot_locales` và `LocalePack` của ngôn ngữ đó đã có đầy đủ lưới bảo vệ (`order_claim_patterns`, parser tiền tệ).
   - Ngôn ngữ chưa bật Autopilot hoặc ngôn ngữ lạ ngoài danh mục cài đặt **không bao giờ làm mất tin của khách**: hệ thống vẫn tạo bản nháp ở chế độ `Learning` để nhân viên duyệt gửi.

## Alternatives considered

- **Một cột `language` duy nhất ở bảng `tenants`.** Đơn giản nhưng sai thực tế vận hành: shop ở Việt Nam không thể trả lời khách du lịch bằng tiếng Anh trên cùng fanpage/website, và hai nhân viên khác quốc tịch không dùng được giao diện riêng.
- **Viết `if/elif` theo ngôn ngữ trong từng module (`rules.py`, `order_flow.py`, `text.py`).** Nhanh cho 2 ngôn ngữ đầu nhưng thành nợ kỹ thuật khó bảo trì từ ngôn ngữ thứ 3, dễ quên cập nhật một chốt chặn an toàn (ví dụ quên regex chặn tự chốt đơn ở ngôn ngữ mới).
- **Tách System Prompt riêng cho từng ngôn ngữ hoặc buộc dịch toàn bộ kho tri thức trước khi chạy.** Phá vỡ tỉ lệ trúng Prompt Cache khi lưu lượng đa ngôn ngữ xen kẽ và dựng rào cản khởi động lớn cho chủ shop nhỏ.
- **Cho phép LLM tự quy đổi giá sang ngoại tệ khách hỏi.** Rủi ro pháp lý và thương mại cao do tỉ giá biến động và làm trượt lưới kiểm số tiền xác định `validate_draft`.

## Consequences

- Cần các migration nhỏ, tương thích ngược 100% (mặc định `'vi'` và `'VND'` cho toàn bộ dữ liệu hiện hữu) trên `tenants`, `users`, `conversations`, `faq_entries`, `knowledge_docs` và `eval_cases`.
- Tầng `shared/domain/locales/` trở thành nguồn sự thật duy nhất cho quy tắc ngôn ngữ; CI có bài test kiểm tính hợp lệ và độ phủ regex an toàn của mọi file `.toml` trong registry.
- `SendGate` có thêm lý do chặn tường minh `locale_not_enabled` / `locale_unverified`, cùng các chỉ số Prometheus phân tách chất lượng và độ trễ theo `locale`.
- Widget giữ nguyên ngân sách `loader.js <= 4 kB` gzip bằng cách chỉ đóng gói sẵn từ điển mặc định và tải lười (lazy-load) các gói ngôn ngữ mở rộng khi cần.

## Conditions to revisit

- Khi có shop bán đa bảng giá niêm yết thật sự (ví dụ sản phẩm có giá USD cố định riêng khác giá VND chứ không chỉ một đồng tiền gốc) ⇒ mở rộng bảng giá `catalog_item_prices (item_id, currency, price_minor)`.
- Khi tỉ lệ tìm trượt sản phẩm do LLM dịch từ khóa `search_products` vượt 10% trên tập eval đa ngôn ngữ ⇒ chuyển nhánh hybrid `pgvector` (`bge-m3`) từ tùy chọn sang mặc định.
- Khi số ngôn ngữ vận hành đồng thời của một shop vượt 5 ngôn ngữ và chủ shop cần quy trình dịch thuật có duyệt phiên bản riêng cho toàn bộ FAQ ⇒ bổ sung bảng `faq_translations` gắn với `knowledge_releases`.
