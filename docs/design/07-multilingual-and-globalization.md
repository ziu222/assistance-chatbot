# Thiết kế bước 6: Kiến trúc đa ngôn ngữ, đa tiền tệ và hạ tầng chịu lỗi cấp Production

- Trạng thái: **Đã triển khai (Implemented — P2 scale modules ONNX INT8 & pgvector hoãn có điều kiện theo tải thực tế)** — Quyết định kiến trúc cốt lõi: [ADR-0040](../adr/0040-multilingual-locale-packs-and-currency.md).
- Ngày: 2026-12-07
- Liên quan:
  - [ADR-0017](../adr/0017-widget-iframe-token-origin.md) (ngân sách dung lượng `loader.js <= 4 kB` gzip và cô lập iframe);
  - [ADR-0021](../adr/0021-simple-knowledge-router.md) & [ADR-0028](../adr/0028-prompt-layout-for-caching.md) (tìm kiếm tri thức và bố cục giữ Prompt Cache);
  - [ADR-0030](../adr/0030-stateless-model-durable-knowledge.md) (model phi trạng thái, có thể dùng classifier cấu trúc đa ngôn ngữ);
  - [ADR-0033](../adr/0033-single-send-gate-for-automatic-messages.md) & [ADR-0039](../adr/0039-per-intent-autopilot-behind-send-gate.md) (cổng gửi `SendGate` mặc định chặn và tự hạ cấp);
  - [03-order-flow-and-unified-inbox.md](03-order-flow-and-unified-inbox.md) (thu đơn đa kênh, không tự chốt đơn).

---

## 1. Vấn đề

Atlas đã vận hành trọn vẹn chu trình **Manual → Shadow → Learning → Autopilot** trên đa kênh (Webchat, Messenger, Zalo OA), nhưng toàn bộ các lớp bảo vệ bằng code hiện giả định khách hàng và chủ shop dùng **tiếng Việt + VND**:

1. **Khóa cứng từ vựng & regex an toàn:** `agent_runtime/rules.py` trả câu chào tiếng Việt kể cả khi khách nhắn `"Hello"`; `claims_order_placed` trong `orders/domain/order_flow.py` chỉ bắt các mẫu câu tiếng Việt nên nháp tiếng Anh *"Your order has been confirmed"* có thể lọt lưới kiểm tra; `extract_amounts` và `extract_phone` chỉ hiểu quy ước số tiền VND và đầu số Việt Nam.
2. **Điểm mù tìm kiếm xuyên ngôn ngữ:** `catalog_items` tìm bằng `pg_trgm` trên chuỗi đã bỏ dấu `fold()`. Khi catalog lưu `"Áo khoác gió"` nhưng khách nước ngoài hỏi `"windbreaker jacket"`, đối sánh ký tự trả về rỗng.
3. **Nhu cầu cấu hình linh hoạt ở quy mô thật:**
   - Shop nội địa cần bật thêm `en`, `ja`, `ko`… để phục vụ khách nước ngoài ngay trên cùng kênh chat mà không phải dịch tay hàng trăm FAQ.
   - Shop quốc tế cần chọn đồng tiền gốc (`USD`, `THB`, `SGD`, `JPY`…), định dạng số điện thoại quốc tế, gói kiến thức mẫu theo ngôn ngữ của họ, và giao diện Admin riêng cho từng nhân viên.
   - Đội ngũ phát triển cần khả năng **thêm một ngôn ngữ mới chỉ bằng file khai báo**, không sửa mã nguồn lõi, kèm cơ chế chịu lỗi (circuit breaker, graceful degradation) để bất kỳ sự cố nhận diện ngôn ngữ, thiếu bản dịch hay lỗi classifier nào cũng không bao giờ làm rớt tin nhắn của khách.

---

## 2. Mục tiêu và ngoài phạm vi

### Mục tiêu
- **Cấu hình ngôn ngữ đa tầng:** tách bạch ngôn ngữ mặc định/hỗ trợ của shop (`tenants`), ngôn ngữ giao diện của từng nhân viên (`users`), và ngôn ngữ động của từng hội thoại (`conversations`).
- **Mở rộng N ngôn ngữ không sửa code lõi:** gom toàn bộ từ khóa, mẫu câu hệ thống, regex chặn chốt đơn, nhãn trường đơn hàng và đơn vị tiền tệ vào **`LocalePack` Registry (`locales/*.toml`)** được kiểm chứng tự động trên CI.
- **Đa tiền tệ & SĐT chuẩn quốc tế:** hỗ trợ mọi đồng tiền ISO-4217 qua đơn vị nguyên nhỏ nhất (`amount_minor`) và chuẩn số điện thoại E.164, giữ nguyên độ chính xác tuyệt đối của `validate_draft`.
- **Bảo toàn hiệu năng & Prompt Cache:** không tách nhiều System Prompt, không làm giảm tỉ lệ cache hit của khối `<knowledge>`, giữ `loader.js <= 4 kB` gzip.
- **Hạ tầng chịu lỗi (Fault-Tolerant by Design):** mọi thành phần mới (nhận diện ngôn ngữ, bản dịch cấu hình, tìm kiếm xuyên ngôn ngữ, ONNX classifier) đều có đường lùi xác định (deterministic fallback), fail-closed ở cổng gửi tự động (`SendGate`) nhưng fail-open về chế độ nháp có người duyệt (`Learning`).

### Ngoài phạm vi (có chủ đích)
- Tự động quy đổi tỉ giá ngoại tệ theo thời gian thực khi báo giá (cấm tuyệt đối để tránh sai lệch giá cam kết).
- Hệ thống quản lý dịch thuật chuyên nghiệp (TMS / CAT tool) cho người dịch bên thứ ba.
- Dịch máy tự động tin nhắn của nhân viên gõ tay trước khi gửi cho khách (có thể làm thành tính năng gợi ý của `authoring` ở giai đoạn sau, nhân viên vẫn là người bấm gửi).

---

## 3. Mười bất biến kiến trúc (Invariants)

1. **Tương thích ngược 100%:** mọi tenant hiện hữu mặc định `default_locale = 'vi'`, `supported_locales = ['vi']`, `currency = 'VND'` và tiếp tục chạy y hệt hành vi trước khi nâng cấp mà không cần cấu hình lại.
2. **Lõi không rẽ nhánh theo mã ngôn ngữ:** cấm viết `if locale == "vi"` hay nhúng chuỗi ngôn ngữ cứng trong `agent_runtime`, `conversation_policy`, `orders`, `outbound`. Mọi tra cứu đi qua `LocaleRegistry`.
3. **Tầng `domain/` giữ thuần tuyệt đối (`test_architecture.py`):** các file `.toml` của `LocalePack` được nạp một lần vào bộ nhớ bất biến (`MappingProxyType` / frozen dataclass), biên dịch sẵn regex; hàm domain chỉ nhận đối tượng `LocalePack` thuần, không đọc đĩa lúc xử lý request.
4. **Không tự quy đổi tiền tệ:** nháp trả lời bắt buộc báo đúng con số và đơn vị tiền tệ của catalog/tri thức shop; `validate_draft` chặn mọi con số không khớp `known_amounts` theo quy tắc `CURRENCY_SPECS[tenant.currency]`.
5. **Một prefix cache duy nhất cho mỗi bản phát hành tri thức:** khối `SAFETY` + `DRAFT` + `<knowledge>` không đổi theo ngôn ngữ của từng khách vãng lai.
6. **Chống nhấp nháy ngôn ngữ (Locale Hysteresis):** các tin ngắn dưới ngưỡng ký tự chữ cái hoặc chỉ chứa mã SKU, số lượng, số điện thoại, `"OK"`, `"Yes"` không được tự ý đổi `conversations.locale` đang ổn định.
7. **Autopilot khóa kép theo `(intent, locale)`:** `SendGate` chặn tự gửi (`reason = "locale_not_enabled"`) nếu `conversations.locale` chưa nằm trong `tenants.autopilot_locales` hoặc chưa vượt bài kiểm định eval của ngôn ngữ đó.
8. **Ngôn ngữ chưa hỗ trợ vẫn không mất nháp:** nếu khách nhắn bằng ngôn ngữ chưa có `LocalePack` (ví dụ tiếng Pháp `fr` khi hệ thống mới cài `vi, en, ja`), `AgentRunner` vẫn có thể soạn nháp cho nhân viên ở chế độ `Learning`, nhưng `SendGate` luôn chặn gửi tự động (`reason = "locale_pack_missing"`).
9. **Kiểm tra kiểu tĩnh cho từ điển UI:** mọi gói ngôn ngữ trên `widget/` và `frontend/` phải thỏa cùng một interface TypeScript; thiếu một khóa dịch phải làm gãy bước `tsc --noEmit` trên CI.
10. **Mọi SQL mới vẫn lọc `tenant_id`:** không có bảng cấu hình ngôn ngữ hay bản dịch nào của shop được truy vấn mà thiếu `tenant_id`.

---

## 4. Mô hình dữ liệu, Tiền tệ & Schema

### 4.1. Mở rộng Schema cơ sở dữ liệu (tương thích ngược)

```sql
-- 1. Cấu hình bản địa hóa cấp shop
ALTER TABLE tenants
  ADD COLUMN default_locale     text NOT NULL DEFAULT 'vi',
  ADD COLUMN supported_locales  text[] NOT NULL DEFAULT ARRAY['vi']::text[],
  ADD COLUMN autopilot_locales  text[] NOT NULL DEFAULT ARRAY['vi']::text[],
  ADD COLUMN currency           text NOT NULL DEFAULT 'VND',
  ADD CONSTRAINT ck_tenant_default_in_supported
    CHECK (default_locale = ANY(supported_locales)),
  ADD CONSTRAINT ck_tenant_autopilot_in_supported
    CHECK (autopilot_locales <@ supported_locales);

-- 2. Ngôn ngữ giao diện riêng của từng nhân viên
ALTER TABLE users
  ADD COLUMN ui_locale text NOT NULL DEFAULT 'vi';

-- 3. Ngôn ngữ hội thoại hiện hành của khách
ALTER TABLE conversations
  ADD COLUMN locale            text,
  ADD COLUMN locale_source     text NOT NULL DEFAULT 'default'
    CHECK (locale_source IN ('default', 'widget_hint', 'detected', 'staff_override')),
  ADD COLUMN locale_updated_at timestamptz;

-- 4. Ngôn ngữ của mục tri thức và bộ ca kiểm định
ALTER TABLE faq_entries    ADD COLUMN locale text NOT NULL DEFAULT 'vi';
ALTER TABLE knowledge_docs ADD COLUMN locale text NOT NULL DEFAULT 'vi';
ALTER TABLE eval_cases     ADD COLUMN locale text NOT NULL DEFAULT 'vi';
```

### 4.2. Kiểu `LocalizedText` cho các chuỗi cấu hình nguyên văn

Trong `PolicyConfig` (`welcome.text`, `after_hours.text`, `paused.text`, `handoff_ack.text`) và `OrderFlowConfig` (`confirm_text`, `payment_text`), cấu hình JSONB chấp nhận **cả chuỗi đơn cũ lẫn bản đồ đa ngôn ngữ** thông qua Pydantic validator thuần:

```python
# Tương thích ngược: "Xin chào {shop_name}" tự chuẩn hóa về {"default": "Xin chào {shop_name}"}
LocalizedText = str | dict[str, str]

def resolve_localized_text(
    value: LocalizedText | None,
    *,
    locale: str,
    default_locale: str,
) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return (
        value.get(locale)
        or value.get(default_locale)
        or value.get("default")
        or next(iter(value.values()), None)
    )
```

Nhờ thứ tự fallback `locale → default_locale → "default" → bản bất kỳ đầu tiên`, hệ thống **không bao giờ ném lỗi thiếu bản dịch** lúc chạy thật.

### 4.3. Chuẩn hóa Tiền tệ (`CURRENCY_SPECS`) & Số điện thoại (`E.164`)

Bảng đặc tả tiền tệ bất biến trong `shared/domain/currency.py`:

| Mã (`ISO-4217`) | `decimals` | Dấu phân nhóm ngàn | Dấu thập phân | Ký hiệu / Từ khóa nhận diện |
|---|---|---|---|---|
| `VND` | `0` | `.` hoặc `,` (3 chữ số) | *(không dùng)* | `₫`, `đ`, `vnd`, `dong`, `k` (`×1000`), `tr`/`trieu` (`×1000000`) |
| `USD` | `2` | `,` | `.` | `$`, `usd`, `dollar`, `dollars` |
| `JPY` | `0` | `,` | *(không dùng)* | `¥`, `円`, `jpy`, `yen` |
| `THB` | `2` | `,` | `.` | `฿`, `thb`, `baht`, `บาท` |

- Giá sản phẩm lưu ở đơn vị nguyên nhỏ nhất (`price_minor`: ví dụ `$25.50` lưu `2550`, `149.000₫` lưu `149000`; cột `price_vnd` cũ được giữ alias hoặc đổi tên có view/property tương thích trong quá trình chuyển tiếp).
- `extract_amounts(text, currency, locale_pack)` tách số tiền chính xác theo `decimals` và dấu phân cách của `currency`, tránh tuyệt đối lỗi nhận nhầm `$25.50` thành `2550` đô hay `250.000đ` thành `250` đồng.
- `extract_phone(texts, default_country_code)` hỗ trợ cả số nội địa theo quốc gia mặc định của shop (`09xxxxxxxx` → `+849xxxxxxxx`) lẫn mọi số quốc tế chuẩn **E.164** (`+\d{7,15}`) khi shop bật nhận đơn quốc tế.

---

## 5. `LocalePack` Registry & Nhận diện ngôn ngữ chống nhấp nháy

### 5.1. Cấu trúc một gói ngôn ngữ (`shared/domain/locales/en.toml`)

```toml
code = "en"
name = "English"
native_name = "English"
script = "latin"

[rules]
greeting_words = ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"]
thanks_words = ["thanks", "thank", "you", "thx", "ty", "appreciated"]
handoff_phrases = [
  "talk to a person",
  "talk to human",
  "human agent",
  "real person",
  "live agent",
  "customer service representative",
  "speak to manager",
  "refund",
  "scam",
]
greeting_reply = "Hello! How can I help you today?"
thanks_reply = "You're welcome! Let me know if you need anything else."

[safety]
# Chặn bot tự nhận đã chốt đơn (ADR-0035)
order_claim_patterns = [
  "order (has been |is )?(confirmed|placed|completed|created)",
  "successfully placed your order",
  "we have confirmed your order",
]

[order_fields]
product = "product"
variant = "size/color"
quantity = "quantity"
name = "recipient name"
phone = "phone number"
address = "delivery address"
delivery_time = "preferred delivery time"
note = "note"
```

### 5.2. Thuật toán nhận diện ngôn ngữ thuần có trễ (Hysteretic Locale Detection)

Chạy hoàn toàn bằng hàm thuần trong `< 0.5 ms` (không gọi mạng, không phụ thuộc dịch vụ ngoài):

1. **Ưu tiên 1 (`staff_override`):** Nếu nhân viên đã ghim tay ngôn ngữ hội thoại trên Inbox, giữ nguyên không tự ghi đè.
2. **Ưu tiên 2 (Chữ viết đặc trưng — Script Check):** Nếu tin chứa ký tự đặc trưng (Nhật Hiragana/Katakana `ja`, Hàn Hangul `ko`, Thái `th`, Trung Hán tự `zh`) vượt ngưỡng `>= 2` ký tự ⇒ xác định tức thì với độ tin cậy cao.
3. **Ưu tiên 3 (Latin Script — `vi` vs `en` vs `id`…):**
   - Nếu tin ngắn (`< 6` ký tự chữ cái) hoặc chỉ gồm mã SKU / con số / từ trung tính (`"OK"`, `"M"`, `"2"`, `"yes"`, SĐT) ⇒ **giữ nguyên `conversations.locale` hiện tại** (nếu hội thoại mới chưa có `locale`, lấy `widget_hint` từ `Accept-Language`/`data-lang` nếu nằm trong `tenant.supported_locales`, ngược lại lấy `tenant.default_locale`).
   - Nếu có dấu thanh tiếng Việt đặc trưng (`ă, â, ê, ô, ơ, ư, đ` và tổ hợp dấu thanh) ⇒ `'vi'`.
   - Với chữ Latin không dấu: chấm điểm stopword / từ vựng đặc trưng trên các gói trong `tenant.supported_locales` (ví dụ tiếng Việt không dấu `khong, nhieu, bao nhieu, con hang, gia bn, shop oi` so với tiếng Anh `how much, available, shipping, price, size, please`). Chỉ đổi `conversations.locale` sang ngôn ngữ mới khi điểm vượt ngưỡng chênh lệch rõ ràng (`margin >= 2` token đặc trưng).

---

## 6. AI Runtime, Tìm kiếm Xuyên Ngôn Ngữ & Classifier Đa Ngôn Ngữ

### 6.1. Bố cục Prompt giữ nguyên 100% Prompt Cache (`ADR-0028`)

```
┌──────────────────────────────────────────────────────────────────────┐
│ [STATIC PREFIX — ĐƯỢC CACHE CHUNG CHO MỌI KHÁCH TRÊN CÙNG SHOP]      │
│ 1. SAFETY (bất biến chống prompt injection)                          │
│ 2. DRAFT INSTRUCTIONS (quy tắc trích nguồn, cấm tự đổi tỉ giá)       │
│ 3. <knowledge release="v12"> (FAQ + Docs của shop ở ngôn ngữ gốc)    │
├──────────────────────────────────────────────────────────────────────┤
│ [DYNAMIC SUFFIX — THEO TỪNG HỘI THOẠI, KHÔNG PHÁ CACHE PREFIX]       │
│ 4. <reply_policy locale="en" catalog_locale="vi" currency="VND"      │
│      convert_currency="false" />                                     │
│ 5. <order_flow> (render nhãn trường theo LocalePack["en"])           │
│ 6. <conversation_history> & <customer_messages>                      │
└──────────────────────────────────────────────────────────────────────┘
```

### 6.2. Chiến lược tìm kiếm Catalog xuyên ngôn ngữ (2 cấp độ chịu lỗi)

1. **Cấp độ 1 — Dịch từ khóa tại Tool Schema (mặc định, 0 phụ thuộc mới):**
   - Công cụ `search_products(query: str, catalog_query: str | None = None)` hướng dẫn model: khi `locale != catalog_locale`, truyền đồng thời từ gốc của khách (`query="windbreaker"`) và từ dịch sang ngôn ngữ catalog (`catalog_query="áo khoác gió"`). Router tìm hợp nhất cả hai trên `pg_trgm` (bắt được cả mã SKU tiếng Anh lẫn tên sản phẩm tiếng Việt).
2. **Cấp độ 2 — Hybrid `pg_trgm` + `pgvector` đa ngôn ngữ (`BAAI/bge-m3`):**
   - Khi bật cờ tính năng `ENABLE_MULTILINGUAL_VECTOR_SEARCH=true`, mỗi mục `catalog_items` và `faq_entries` khi phát hành được tính sẵn vector đa ngôn ngữ ở background worker.
   - Lúc truy vấn: kết hợp điểm `Reciprocal Rank Fusion (RRF)` giữa `pg_trgm` (khớp chính xác SKU/số hiệu) và `pgvector` (khớp ngữ nghĩa Việt–Anh–Nhật–Thái).

### 6.3. Classifier Đa Ngôn Ngữ ONNX INT8 với Confidence Routing

- Dùng **1 model duy nhất** đa ngôn ngữ (`mDeBERTa-v3-base` hoặc `XLM-RoBERTa-base` xuất sang ONNX INT8, ~120 MB) chạy trên CPU cho toàn bộ ngôn ngữ, phân loại vào đúng 9 intent chuẩn + cờ `is_injection`:
  - `confidence >= 0.85` và `latency <= 25 ms` ⇒ dùng ngay kết quả phân loại, tiết kiệm hoàn toàn lượt gọi LLM `classify`.
  - `confidence < 0.85` hoặc câu nhiều ý (`multi_intent`) hoặc ONNX runtime lỗi/timeout ⇒ tự động chuyển tiếp sang bước `classify` bằng LLM như hiện tại.

---

## 7. Hạ tầng chịu lỗi, Khả năng mở rộng & Quan sát (Production Resilience)

Hệ thống tuân thủ nguyên tắc **không có điểm lỗi đơn lẻ nào từ tầng ngôn ngữ được làm gián đoạn luồng nhận/trả lời tin nhắn**:

| Sự cố / Tình huống biên | Hành vi chịu lỗi xác định (Graceful Degradation) | Tác động tới khách & nhân viên |
|---|---|---|
| Tin nhắn pha trộn 2 ngôn ngữ hoặc teencode lạ không nhận diện được | Giữ nguyên `conversations.locale` gần nhất (hoặc `tenant.default_locale`), không báo lỗi | Bot/nhân viên vẫn xử lý bình thường |
| Khách nhắn bằng ngôn ngữ chưa cài `LocalePack` (vd `fr`, `de`) | Dùng fallback `LocalePack[tenant.default_locale]` cho cấu trúc + `SendGate` khóa tự gửi (`locale_pack_missing`) | Nháp vẫn được tạo ở chế độ `Learning` cho nhân viên duyệt |
| Chủ shop bật ngôn ngữ mới nhưng quên dịch tin tự động `welcome` / `after_hours` | `resolve_localized_text` tự rơi về bản `tenant.default_locale` + hiển thị cảnh báo vàng trên trang cấu hình | Không bao giờ xảy ra lỗi `500` hay gửi tin rỗng |
| Sidecar / thư viện ONNX Classifier quá tải hoặc treo (`> 25 ms`) | Circuit breaker mở sau 3 lỗi liên tiếp, chuyển 100% sang LLM `classify` trong 60 giây rồi tự thử lại (half-open) | Độ trễ tăng nhẹ về mức baseline LLM, 0 lỗi hội thoại |
| Nhánh embedding / `pgvector` chậm hoặc chưa đồng bộ kịp catalog mới | Timeout cứng `50 ms`, tự rơi về `pg_trgm` + `catalog_query` đã dịch | Luôn tìm được theo SKU và từ khóa dịch |
| Model vô tình trả lời sai ngôn ngữ hoặc tự đổi tỉ giá sang USD | `validate_draft` bắt lỗi `amount_mismatch` / `locale_mismatch`, đánh dấu `grounded = false` | Tin sai bị chặn tuyệt đối trước `SendGate`, không bao giờ tới tay khách |

### Chỉ số quan sát (Prometheus Metrics & Grafana)
Bổ sung vào `shared/infrastructure/metrics.py` (giữ cardinality thấp — chỉ gắn nhãn theo các mã `locale` hợp lệ trong registry, gộp mã lạ thành `"other"` để chống nổ series Prometheus!):
- `atlas_inbound_locale_total{locale}`: phân bố ngôn ngữ thực tế của khách theo thời gian thực.
- `atlas_send_gate_blocked_total{reason}`: thêm nhãn lý do `locale_not_enabled`, `locale_pack_missing`.
- `atlas_classifier_requests_total{backend="onnx|llm_fallback", outcome}` & `atlas_classifier_duration_seconds`.
- `atlas_retrieval_requests_total{mode="hybrid|trgm_only|fallback_on_error"}`.

---

## 8. Hợp đồng API, Widget & Admin SPA

### 8.1. REST API Quản trị
- `GET /api/v1/locales`: trả danh sách các `LocalePack` và `CURRENCY_SPECS` hệ thống đang hỗ trợ (để UI dựng dropdown động, thêm file `.toml` mới là UI tự có mà không cần sửa code frontend).
- `GET /api/v1/tenant/localization` & `PATCH /api/v1/tenant/localization` (`Csrf`, quyền `policy.manage` / `owner`): cập nhật `default_locale`, `supported_locales`, `autopilot_locales` (server kiểm đã đạt ngưỡng eval cho ngôn ngữ đó mới cho bật!), `currency`.
- `PATCH /api/v1/auth/me/preferences` (`Csrf`): nhân viên đổi `ui_locale` cá nhân.
- `PATCH /api/v1/conversations/{id}/locale` (`Csrf`, quyền `conversation.reply`): nhân viên ghim/đổi tay ngôn ngữ hội thoại (`locale_source = 'staff_override'`).

### 8.2. Widget Nhúng & Trang Chat Độc Lập (`/w/{key}`, `/c/{key}`)
- `loader.ts` hỗ trợ `data-lang="auto | vi | en | ..."` và API JS `window.AtlasChat.setLocale(code)`.
- Khi tạo phiên `POST /public/webchat/v1/sessions`, widget gửi gợi ý `locale_hint` (server kiểm hợp lệ, không tin mù quáng) để tin chào `welcome` đầu tiên hiển thị đúng ngay ngôn ngữ trình duyệt của khách nếu shop có hỗ trợ.
- Từ điển `vi` và `en` được đóng gói sẵn; các ngôn ngữ thứ 3 trở đi được nạp động (`import(`./locales/${lang}.ts`)`) chỉ khi cần, bảo toàn tuyệt đối ngân sách `loader.js <= 4 kB` gzip.

### 8.3. Admin SPA (`frontend/`)
- Thiết lập tầng `frontend/src/shared/i18n/` nhẹ (không kéo dependency nặng), dùng React Context + kiểu tĩnh `type TranslationSchema = typeof viMessages`.
- Trong Inbox, mỗi hội thoại hiện huy hiệu ngôn ngữ nhỏ (`VI`, `EN`, `JA`…) cạnh huy hiệu kênh (`Web`, `Messenger`, `Zalo OA`) để nhân viên biết ngay khách đang dùng ngôn ngữ nào và có thể đổi nhanh nếu cần.

---

## 9. Kiểm định Evals Đa Ngôn Ngữ & Cổng Mở Autopilot

1. **Mở rộng `sim_shop` và `validate.py`:** mỗi ca trong `tasks.json` có trường tùy chọn `"locale"` (mặc định `"vi"`). Bổ sung bộ ca chuẩn cho mỗi ngôn ngữ mới (tối thiểu 25 ca phủ báo giá, tồn kho, ngoài giờ, thu đơn, và prompt injection bằng ngôn ngữ đó).
2. **Kiểm định tự động mọi `LocalePack` trên CI (`test_locale_packs.py`):**
   - Mọi file `locales/*.toml` phải parse đúng schema, biên dịch được mọi regex, không có regex rỗng hay khớp nhầm câu thông thường (positive & negative test cases bắt buộc trong từng gói).
3. **Điều kiện bật Autopilot cho ngôn ngữ mới:**
   - Giống như đặc quyền theo `intent` (ADR-0039), chủ shop chỉ bật được ngôn ngữ `L` vào `autopilot_locales` khi gói `LocalePack[L]` tồn tại và bộ ca kiểm định chuẩn của ngôn ngữ `L` đạt 100% trên các chiều an toàn (`grounded`, `amounts`, `forbidden`, `order_claim`).
