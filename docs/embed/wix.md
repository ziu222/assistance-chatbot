# Nhúng Atlas Chat vào Wix

## 1. Dán mã nhúng

> Tính năng Custom Code trên Wix yêu cầu gói đã gắn tên miền riêng (Premium Plan).

1. Vào **Wix Dashboard → Settings → Custom Code** (trong mục *Development & Integrations*).
2. Bấm **+ Add Custom Code**.
3. Dán đoạn mã sau vào ô code snippet:
   ```html
   <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
   ```
4. Cấu hình:
   - **Name:** `Atlas Chat`
   - **Add Code to Pages:** chọn **All pages** → **Load code once**
   - **Place Code in:** chọn **Body - end**
5. Bấm **Apply** và **Publish** lại site.

## 2. Thêm domain vào allowlist

Trong **Admin Inbox → Kênh → Webchat**, thêm đầy đủ domain thật (ví dụ `https://shopcuaban.com` và `https://www.shopcuaban.com`).

## 3. Lưu ý hay gặp trên Wix

- **Chế độ Editor / Preview:** Custom Code của Wix chỉ chạy trên **trang đã publish**, không chạy trong trình chỉnh sửa Wix Editor.
- **Cookie Consent Banner của Wix:** đặt loại script là **Essential** (hoặc **Functional**) nếu bạn muốn nút chat hiển thị ngay mà không chờ khách đồng ý marketing cookie.
