# Nhúng Atlas Chat vào HTML tĩnh, React / Vite và Next.js

## 1. HTML tĩnh

Dán trực tiếp thẻ `<script>` ngay trước thẻ đóng `</body>` trong file HTML:

```html
<script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
```

## 2. React / Vite (SPA)

Dán thẻ `<script>` vào cuối `<body>` trong file `index.html` ở gốc dự án:

```html
<body>
  <div id="root"></div>
  <script type="module" src="/src/main.tsx"></script>
  <script src="https://<atlas-host>/widget/loader.js" data-key="wpk_..." async></script>
</body>
```

Vì widget sống ngoài `#root` (trong Shadow DOM riêng), khi SPA chuyển route nội bộ, hội thoại và trạng thái khung chat vẫn được giữ nguyên mà không bị mount lại.

## 3. Next.js (App Router & Pages Router)

### App Router (`app/layout.tsx`)
```tsx
import Script from "next/script";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi">
      <body>
        {children}
        <Script
          src="https://<atlas-host>/widget/loader.js"
          data-key="wpk_..."
          strategy="afterInteractive"
        />
      </body>
    </html>
  );
}
```

### Pages Router (`pages/_app.tsx`)
Dùng cùng component `<Script src="..." data-key="wpk_..." strategy="afterInteractive" />` bên trong `App`.

## 4. Thêm domain vào allowlist & CSP

- Trong **Admin Inbox → Kênh → Webchat**, thêm đầy đủ origin chạy thật (`https://...`) và origin local khi dev (ví dụ `http://localhost:5173` hoặc `http://localhost:3000`).
- Nếu server/reverse-proxy (Nginx, Vercel, Cloudflare) có bật header `Content-Security-Policy`, bổ sung `https://<atlas-host>` vào:
  - `script-src` (cho phép tải `loader.js`)
  - `frame-src` (cho phép hiển thị iframe `/w/<public_key>`)
