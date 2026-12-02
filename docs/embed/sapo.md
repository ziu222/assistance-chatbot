# Nhúng Atlas Chat vào Sapo

## 1. Dán mã nhúng

1. Đăng nhập quản trị Sapo Web → chọn **Website → Giao diện**.
2. Tại giao diện đang kích hoạt, bấm **Tùy chỉnh → Chỉnh sửa HTML/CSS** (hoặc **Thao tác → Sửa code**).
3. Mở file `theme.bwt` (trong thư mục `layout/`).
4. Dán đoạn mã ngay trước thẻ đóng `</body>`:
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
5. Bấm **Lưu** và tải lại trang web (Ctrl+F5) để kiểm tra.

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm:
- Domain chính thức của shop (`https://shopcuaban.vn`, kèm `https://www.shopcuaban.vn` nếu dùng).
- Domain phụ Sapo (`https://<ten-shop>.mysapo.net`) nếu cần kiểm thử trước khi trỏ tên miền.

## 3. Lưu ý hay gặp trên Sapo

- **Bắt buộc HTTPS:** đảm bảo site Sapo đã bật SSL (`https://`); nếu khai báo `http://` trong allowlist nhưng khách vào `https://` thì iframe sẽ bị từ chối.
- **Trùng nút chat cũ (Zalo/Messenger nổi ở góc phải):** tắt widget chat cũ hoặc đổi vị trí nút cũ để không chồng lên nút chat Atlas.
