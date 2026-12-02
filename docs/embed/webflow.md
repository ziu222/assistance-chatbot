# Nhúng Atlas Chat vào Webflow

## 1. Dán mã nhúng

1. Mở **Site Settings → Custom Code** trong Webflow.
2. Tại mục **Footer Code** (trước thẻ `</body>`), dán:
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
3. Bấm **Save Changes**, sau đó bấm **Publish** để xuất bản thay đổi lên domain thật (và staging `.webflow.io` nếu cần).

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm:
- Domain production (`https://shopcuaban.vn`, `https://www.shopcuaban.vn`).
- Domain staging Webflow (`https://<ten-du-an>.webflow.io`) nếu bạn muốn kiểm thử trước khi publish chính thức.

## 3. Lưu ý hay gặp trên Webflow

- **Chưa Publish:** Custom Code chỉ có hiệu lực sau khi bấm **Publish**, không chạy trong Webflow Designer Preview.
- **Ghi đè theo trang:** nếu chỉ muốn hiện chat ở một số trang (ví dụ trang Sản phẩm / Liên hệ), thay vì dán ở Site Settings, hãy dán vào **Page Settings → Before `</body>` tag** của từng trang đó.
