import { Eye, EyeOff, Moon, ShieldCheck, Sun } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ApiError } from "../../shared/api/client";
import { useTheme } from "../../shared/ui";
import { useLogin } from "./api";

function errorText(e: unknown): string {
  if (!(e instanceof ApiError)) return "Không kết nối được máy chủ.";
  if (e.code === "invalid_credentials") return "Email hoặc mật khẩu không đúng.";
  if (e.code === "rate_limited") return `Thử quá nhiều lần. Vui lòng đợi ${e.retryAfter ?? 60} giây.`;
  if (e.code === "tenant_required") return "Tài khoản thuộc nhiều workspace, hãy nhập mã workspace.";
  return "Đăng nhập không thành công.";
}

export function LoginForm() {
  const login = useLogin();
  const { theme, toggleTheme } = useTheme();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [tenant, setTenant] = useState("");
  const needsTenant = login.error instanceof ApiError && login.error.code === "tenant_required";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    login.mutate({ email, password, ...(tenant ? { tenant_slug: tenant } : {}) });
  };

  return (
    <main className="grid min-h-full bg-[var(--bg)] text-[var(--text)] lg:grid-cols-2">
      {/* Left Brand Panel */}
      <section className="hidden flex-col justify-between border-r border-[var(--line)] bg-[var(--panel)] p-12 lg:flex">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[var(--accent)] text-base font-bold text-white">
            A
          </span>
          <div>
            <span className="block text-base font-semibold tracking-tight text-[var(--text)]">
              Atlas
            </span>
            <span className="block text-xs text-[var(--muted)]">
              Trợ lý AI chăm sóc khách hàng &amp; chốt đơn
            </span>
          </div>
        </div>

        <div className="max-w-md space-y-6">
          <h2 className="text-3xl font-semibold tracking-tight text-[var(--text)]">
            Hộp thư CSKH đa kênh — bạn luôn nắm quyền kiểm soát.
          </h2>
          <p className="text-sm leading-relaxed text-[var(--muted)]">
            Gom tin nhắn Webchat, Facebook Messenger và Zalo OA về một chỗ. Trợ lý AI dựa đúng kiến
            thức cửa hàng để trả lời và chuyển ngay cho nhân viên khi gặp câu hỏi khó.
          </p>
          <ul className="space-y-3 pt-2 text-sm text-[var(--text-secondary)]">
            <li className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--accent)]" />
              <span>Kiểm tra bản nháp trước, yên tâm rồi mới bật AI tự động trả lời</span>
            </li>
            <li className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--accent)]" />
              <span>Tự nhận diện tiếng Việt, tiếng Anh, tiếng Nhật và báo đúng giá sản phẩm</span>
            </li>
            <li className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 shrink-0 text-[var(--accent)]" />
              <span>AI ghi nhận thông tin đơn hàng, nhân viên duyệt nhanh chỉ với 1 chạm</span>
            </li>
          </ul>
        </div>

        <p className="text-xs text-[var(--muted)]">Atlas · Hộp thư hỗ trợ khách hàng cho cửa hàng</p>
      </section>

      {/* Right Sign-in Panel */}
      <section className="relative flex flex-col items-center justify-center p-6 sm:p-10">
        <button
          type="button"
          onClick={toggleTheme}
          aria-label="Đổi giao diện sáng/tối"
          className="absolute top-5 right-5 inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] hover:bg-[var(--surface-hover)] hover:text-[var(--text)]"
        >
          {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        <form
          className="w-full max-w-sm space-y-5 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-8"
          onSubmit={submit}
          aria-describedby={login.error ? "login-error" : undefined}
        >
          <div className="space-y-1.5">
            <div className="mb-3 flex items-center gap-2.5 lg:hidden">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--accent)] text-sm font-bold text-white">
                A
              </span>
              <span className="text-sm font-semibold text-[var(--text)]">Atlas</span>
            </div>
            <h1 className="text-xl font-semibold tracking-tight text-[var(--text)]">
              Hộp thư hỗ trợ
            </h1>
            <p className="text-xs text-[var(--muted)]">
              Đăng nhập bằng tài khoản nhân viên của cửa hàng.
            </p>
          </div>

          <div className="space-y-4">
            <label className="grid gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
              Email
              <input
                type="email"
                autoComplete="username"
                placeholder="owner@shop.test"
                required
                className="h-10 w-full rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-sm"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </label>

            <div className="grid gap-1.5">
              <label
                htmlFor="login-password"
                className="text-xs font-medium text-[var(--text-secondary)]"
              >
                Mật khẩu
              </label>
              <div className="relative">
                <input
                  id="login-password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  className="h-10 w-full rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] pr-10 pl-3 text-sm"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Ẩn ký tự" : "Hiện ký tự"}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded p-1 text-[var(--muted)] hover:text-[var(--text)]"
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {(needsTenant || tenant) && (
              <label className="grid gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
                Mã workspace
                <input
                  className="h-10 w-full rounded-lg border border-[var(--line-strong)] bg-[var(--panel)] px-3 text-sm"
                  value={tenant}
                  onChange={(e) => setTenant(e.target.value)}
                />
              </label>
            )}
          </div>

          {login.error && (
            <p
              id="login-error"
              className="rounded-lg border border-red-500/30 bg-[var(--danger-soft)] px-3 py-2 text-xs font-medium text-[var(--danger)]"
              role="alert"
            >
              {errorText(login.error)}
            </p>
          )}

          <button
            type="submit"
            disabled={login.isPending}
            className="h-10 w-full rounded-lg bg-[var(--accent)] text-sm font-semibold text-white hover:bg-[var(--accent-hover)] disabled:opacity-50"
          >
            {login.isPending ? "Đang đăng nhập…" : "Đăng nhập"}
          </button>
        </form>
      </section>
    </main>
  );
}
