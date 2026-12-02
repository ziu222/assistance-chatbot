# Nhúng Atlas Chat vào WordPress / WooCommerce

## 1. Dán mã nhúng

Chọn một trong hai cách (khuyên dùng Cách A để không mất mã khi cập nhật theme):

### Cách A — Dùng plugin chèn mã footer (khuyên dùng)
1. Cài plugin **WPCode (Insert Headers and Footers)** hoặc tương đương.
2. Vào **Code Snippets → Header & Footer**.
3. Dán đoạn mã vào ô **Footer** (trước thẻ `</body>`):
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
4. Bấm **Save Changes** và xóa cache nếu có dùng WP Rocket / LiteSpeed Cache / Cloudflare.

### Cách B — Chỉnh `footer.php` của Child Theme
1. Vào **Appearance → Theme File Editor** (chọn **Child Theme**).
2. Mở `footer.php`, dán đoạn `<script ...>` ngay trước `</body>` và lưu lại.

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm đầy đủ origin thật của site (ví dụ `https://shopcuaban.vn` và `https://www.shopcuaban.vn` nếu có chuyển hướng không nhất quán).

## 3. Lưu ý hay gặp trên WordPress

- **Plugin tối ưu JS (WP Rocket, Autoptimize, LiteSpeed):** nếu bật "Delay JS" hoặc "Combine JS", loại trừ `loader.js` khỏi danh sách gom/trì hoãn để nút chat hiện ngay.
- **Plugin bảo mật (Wordfence, iThemes, Really Simple SSL) có bật CSP:** cho phép `https://<atlas-host>` trong `script-src` và `frame-src`.
- **Site thử nghiệm / staging:** nhớ thêm cả origin staging (ví dụ `https://staging.shopcuaban.vn`) vào allowlist khi kiểm thử.
