# Nhúng Atlas Chat vào Shopify

## 1. Dán mã nhúng

1. Vào **Shopify Admin → Online Store → Themes**.
2. Tại theme đang chạy, bấm dấu `...` → **Edit code**.
3. Mở file `layout/theme.liquid`.
4. Dán đoạn mã ngay trước thẻ đóng `</body>`:
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
5. Bấm **Save**.

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm:
- Tên miền chính của cửa hàng (ví dụ `https://shopcuaban.com`, `https://www.shopcuaban.com`).
- Tên miền mặc định Shopify (`https://<store>.myshopify.com`) nếu cần thử trước trên bản nháp hoặc theme preview.

## 3. Lưu ý hay gặp trên Shopify

- **Theme Preview:** Shopify mở bản xem trước trên `https://<store>.myshopify.com` — cần có origin này trong allowlist để thấy khung chat khi xem trước.
- **Checkout:** Shopify giới hạn custom script trên trang Checkout tiêu chuẩn; widget hiển thị ở toàn bộ storefront (trang chủ, bộ sưu tập, trang sản phẩm, giỏ hàng).
- **Trình chặn quảng cáo / Safari ITP:** widget dùng token lưu trong origin của iframe nên hoạt động ổn định, không bị script của theme ảnh hưởng.
