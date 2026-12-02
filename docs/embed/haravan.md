# Nhúng Atlas Chat vào Haravan

## 1. Dán mã nhúng

1. Đăng nhập trang quản trị Haravan → chọn **Website → Giao diện**.
2. Tại giao diện đang dùng, bấm **Hành động → Hiệu chỉnh theme (Chỉnh sửa code)**.
3. Mở file `layout/theme.liquid`.
4. Dán đoạn mã ngay trước thẻ đóng `</body>`:
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
5. Bấm **Lưu**.

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm:
- Tên miền chính của shop (ví dụ `https://shopcuaban.vn` và `https://www.shopcuaban.vn`).
- Nếu kiểm thử bằng tên miền phụ mặc định của Haravan, thêm cả `https://<ten-shop>.myharavan.com`.

## 3. Lưu ý hay gặp trên Haravan

- **Chuyển đổi giữa `.myharavan.com` và tên miền riêng:** nếu chỉ khai báo tên miền riêng, mở trang xem trước `.myharavan.com` sẽ bị chặn khung iframe.
- **Nhiều theme / bản sao lưu:** mã nhúng nằm trong `theme.liquid` của từng theme; khi đổi theme mới cần dán lại đoạn mã.
- **Trang thanh toán (checkout):** Haravan có thể không chạy script tùy biến ở bước checkout chuẩn; widget sẽ hoạt động ở trang chủ, danh mục, chi tiết sản phẩm và giỏ hàng.
