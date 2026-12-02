# Hướng dẫn nhúng Atlas Chat Widget lên website

Mọi website đều dùng chung **một dòng snippet** lấy từ màn hình **Kênh → Webchat** trong Admin Inbox:

```html
<script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
```

> Thay `https://<atlas-host>` và `wpk_...` bằng đúng đường dẫn và khóa công khai của shop trong màn hình **Kênh**. Đổi màu sắc, tiêu đề hoặc lời chào trên Admin Inbox sẽ tự áp dụng mà **không cần sửa lại mã nhúng**.

## 1. Hướng dẫn theo từng nền tảng

- [WordPress / WooCommerce](wordpress.md)
- [Haravan](haravan.md)
- [Sapo](sapo.md)
- [Shopify](shopify.md)
- [Wix](wix.md)
- [Webflow](webflow.md)
- [HTML tĩnh, React / Vite, Next.js](html-spa.md)

## 2. Khai báo domain được phép nhúng (`allowed_origins`)

Vì lý do bảo mật (`frame-ancestors` theo ADR-0017), widget **chỉ hiển thị** trên các origin đã khai báo trong **Admin Inbox → Kênh → Webchat → Domain được phép nhúng**:

- Chỉ nhập đúng `scheme://host[:port]`, **không** có dấu `/` hay đường dẫn phía sau.
  - Đúng: `https://shopcuaban.vn`, `https://www.shopcuaban.vn`
  - Sai: `https://shopcuaban.vn/`, `https://shopcuaban.vn/san-pham`, `shopcuaban.vn`
- Nếu website truy cập được bằng cả `https://shop.vn` và `https://www.shop.vn`, cần khai báo **cả hai**.
- Nếu allowlist để trống, khung chat sẽ trả `404` và không hiển thị.

## 3. Lỗi thường gặp & cách kiểm tra nhanh

| Triệu chứng | Nguyên nhân phổ biến | Cách xử lý |
|---|---|---|
| Không thấy nút chat | Trình chặn quảng cáo (AdBlock / Brave Shield) hoặc lỗi mạng chặn `loader.js` | Mở DevTools → tab **Network**, kiểm tra request `loader.js`. Tắt thử ad-blocker hoặc kiểm tra URL `src`. |
| Mở nút chat ra khung trắng hoặc báo bị từ chối | Origin trang web chưa nằm trong `allowed_origins` (hay gặp: thiếu `www.` hoặc nhầm `http://` với `https://`) | Kiểm tra `location.origin` trong Console và thêm đúng giá trị đó vào **Kênh → Webchat**. |
| Console báo `Refused to load the script` hoặc `Refused to frame` | Chính sách **CSP** (`Content-Security-Policy`) của trang chủ chặn host của Atlas | Thêm `https://<atlas-host>` vào `script-src` và `frame-src` trong cấu hình CSP của trang chủ. |
| Giao diện nút chat không bị CSS trang chủ làm vỡ? | Widget chạy trong Shadow DOM đóng + iframe tách biệt | Không cần sửa CSS trang chủ; nếu muốn đổi nhãn nút chat, thêm thuộc tính tùy chọn `data-label="Chat với shop"`. |
| Dán mã hai lần (header và footer) | Hai thẻ `<script>` cùng tải `loader.js` | Loader tự bỏ qua lần nhúng thứ hai; tuy nhiên nên xóa bản trùng để tránh tải thừa. |
