import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  useChannels,
  useCreateMessengerChannel,
  useUpdateChannel,
  type ChannelConnection,
} from "../../entities/channel/api";
import {
  MAX_PAGE_ID_LENGTH,
  MAX_SECRET_LENGTH,
  formatChannelError,
  validateMessengerCreate,
  validateMessengerRotate,
  type MessengerField,
} from "../../entities/channel/form";
import { channelLabel } from "../../entities/conversation/channel";

function ChannelCard({
  connection,
  credentialsConfigured,
}: {
  connection: ChannelConnection;
  credentialsConfigured: boolean;
}) {
  const toggleStatus = useUpdateChannel();
  const rotateSecrets = useUpdateChannel();
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const copyTimer = useRef<number | null>(null);

  const [rotating, setRotating] = useState(false);
  const [pageAccessToken, setPageAccessToken] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [verifyToken, setVerifyToken] = useState("");
  const [rotateError, setRotateError] = useState<string | null>(null);
  const [rotateFields, setRotateFields] = useState<Partial<Record<MessengerField, string>>>({});
  const [rotateSuccess, setRotateSuccess] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
    };
  }, []);

  const clearRotateSecrets = () => {
    setPageAccessToken("");
    setAppSecret("");
    setVerifyToken("");
    setRotateError(null);
    setRotateFields({});
  };

  const closeRotate = () => {
    clearRotateSecrets();
    rotateSecrets.reset();
    setRotating(false);
  };

  const copyWebhook = async () => {
    if (!connection.webhook_url) return;
    try {
      await navigator.clipboard.writeText(connection.webhook_url);
      setCopyError(false);
      setCopied(true);
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
      copyTimer.current = window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
      setCopyError(true);
    }
  };

  const submitRotate = (e: FormEvent) => {
    e.preventDefault();
    setRotateSuccess(null);
    rotateSecrets.reset();

    const validated = validateMessengerRotate({
      page_access_token: pageAccessToken,
      app_secret: appSecret,
      verify_token: verifyToken,
    });
    if (!validated.ok) {
      setRotateError(validated.message);
      setRotateFields(validated.fields);
      return;
    }

    setRotateError(null);
    setRotateFields({});
    rotateSecrets.mutate(
      { id: connection.id, ...validated.data },
      {
        onSuccess: () => {
          clearRotateSecrets();
          setRotating(false);
          setRotateSuccess("Đã cập nhật token/secret mới (được mã hóa trên máy chủ).");
        },
      },
    );
  };

  const isExternal = connection.provider !== "webchat";
  const isMessenger = connection.provider === "messenger";
  const nextStatus = connection.status === "active" ? "disabled" : "active";
  const busy = toggleStatus.isPending || rotateSecrets.isPending;

  return (
    <li className="card channel-card">
      <div className="row channel-card-head">
        <span className={`channel-badge channel-${connection.provider}`}>
          {channelLabel(connection.provider)}
        </span>
        <span className={`badge ${connection.status === "active" ? "ok" : "bad"}`}>
          {connection.status === "active" ? "Đang hoạt động" : "Đã tắt"}
        </span>
        {isExternal && (
          <span className="muted">
            {connection.has_credentials ? "Đã mã hóa credentials" : "Chưa có credentials"}
          </span>
        )}
        <small className="muted channel-created">
          <time dateTime={connection.created_at}>
            {new Date(connection.created_at).toLocaleString("vi-VN")}
          </time>
        </small>
      </div>

      <dl className="kv channel-meta">
        {connection.provider === "webchat" ? (
          <>
            <dt className="muted">Public key</dt>
            <dd>
              <code>{connection.public_key ?? "—"}</code>
            </dd>
          </>
        ) : (
          <>
            <dt className="muted">{isMessenger ? "Page ID" : "Mã tài khoản"}</dt>
            <dd>
              <code>{connection.external_account_id ?? "—"}</code>
            </dd>
          </>
        )}
        {connection.webhook_url && (
          <>
            <dt className="muted">Webhook URL</dt>
            <dd>
              <div className="webhook-row">
                <code className="webhook-url">{connection.webhook_url}</code>
                <button type="button" className="secondary" onClick={() => void copyWebhook()}>
                  Copy Webhook URL
                </button>
                {copied && (
                  <span className="copy-feedback" role="status">
                    Đã sao chép
                  </span>
                )}
              </div>
              {copyError && (
                <p className="error" role="alert">
                  Không sao chép tự động được; hãy chọn và copy URL ở trên.
                </p>
              )}
            </dd>
          </>
        )}
      </dl>

      {isExternal && (
        <div className="row">
          <button
            type="button"
            className="secondary"
            disabled={busy}
            onClick={() => {
              setRotateSuccess(null);
              toggleStatus.reset();
              toggleStatus.mutate({ id: connection.id, status: nextStatus });
            }}
          >
            {connection.status === "active" ? "Tắt kết nối" : "Bật lại"}
          </button>
          {isMessenger && (
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() => {
                if (rotating) closeRotate();
                else {
                  setRotateSuccess(null);
                  rotateSecrets.reset();
                  clearRotateSecrets();
                  setRotating(true);
                }
              }}
            >
              {rotating ? "Đóng form đổi token" : "Đổi token/secret"}
            </button>
          )}
        </div>
      )}

      {toggleStatus.isError && (
        <p className="error" role="alert">
          {formatChannelError(toggleStatus.error)}
        </p>
      )}
      {rotateSuccess && (
        <p className="channel-notice ok" role="status">
          {rotateSuccess}
        </p>
      )}

      {rotating && isMessenger && (
        <form className="channel-rotate stack" onSubmit={submitRotate} autoComplete="off">
          <p className="muted">
            Chỉ nhập các trường muốn đổi; ô để trống sẽ giữ nguyên giá trị đang mã hóa trên máy chủ.
          </p>
          {!credentialsConfigured && (
            <p className="channel-notice warn" role="status">
              Máy chủ chưa cấu hình <code>CHANNEL_CREDENTIALS_KEY</code> nên chưa thể lưu token mới.
            </p>
          )}
          <label>
            Page Access Token mới
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              placeholder="Để trống nếu giữ nguyên"
              value={pageAccessToken}
              onChange={(e) => {
                setPageAccessToken(e.target.value);
                setRotateError(null);
                rotateSecrets.reset();
                setRotateFields((f) => ({ ...f, page_access_token: undefined }));
              }}
            />
            {rotateFields.page_access_token && (
              <small className="error">{rotateFields.page_access_token}</small>
            )}
          </label>
          <label>
            App Secret mới
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              placeholder="Để trống nếu giữ nguyên"
              value={appSecret}
              onChange={(e) => {
                setAppSecret(e.target.value);
                setRotateError(null);
                rotateSecrets.reset();
                setRotateFields((f) => ({ ...f, app_secret: undefined }));
              }}
            />
            {rotateFields.app_secret && <small className="error">{rotateFields.app_secret}</small>}
          </label>
          <label>
            Verify Token mới
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              placeholder="Để trống nếu giữ nguyên"
              value={verifyToken}
              onChange={(e) => {
                setVerifyToken(e.target.value);
                setRotateError(null);
                rotateSecrets.reset();
                setRotateFields((f) => ({ ...f, verify_token: undefined }));
              }}
            />
            {rotateFields.verify_token && <small className="error">{rotateFields.verify_token}</small>}
          </label>
          {(rotateError || rotateSecrets.isError) && (
            <p className="error" role="alert">
              {rotateError ?? formatChannelError(rotateSecrets.error)}
            </p>
          )}
          <div className="row">
            <button type="submit" disabled={busy}>
              {rotateSecrets.isPending ? "Đang cập nhật…" : "Lưu token/secret mới"}
            </button>
            <button type="button" className="link" disabled={busy} onClick={closeRotate}>
              Hủy
            </button>
          </div>
        </form>
      )}
    </li>
  );
}

/** Màn hình quản lý kết nối kênh bán hàng (O5): xem, bật/tắt, xoay vòng token và kết nối Messenger. */
export function ChannelsPage({ canManage }: { canManage: boolean }) {
  const list = useChannels(canManage);
  const createMessenger = useCreateMessengerChannel();

  const [pageId, setPageId] = useState("");
  const [pageAccessToken, setPageAccessToken] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [verifyToken, setVerifyToken] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [createFields, setCreateFields] = useState<Partial<Record<MessengerField, string>>>({});
  const [createSuccess, setCreateSuccess] = useState<string | null>(null);

  if (!canManage) {
    return (
      <div className="admin-page">
        <h1>Kênh bán hàng</h1>
        <section className="card" role="alert">
          <p className="muted">
            Bạn không có quyền quản lý kết nối kênh. Chỉ chủ shop hoặc quản trị viên mới truy cập được mục này.
          </p>
        </section>
      </div>
    );
  }

  const credentialsConfigured = list.data?.credentials_configured ?? true;
  const items = list.data?.items ?? [];

  const clearCreateField = (field: MessengerField) => {
    setCreateError(null);
    setCreateSuccess(null);
    createMessenger.reset();
    setCreateFields((prev) => ({ ...prev, [field]: undefined }));
  };

  const submitMessenger = (e: FormEvent) => {
    e.preventDefault();
    setCreateSuccess(null);
    createMessenger.reset();

    const validated = validateMessengerCreate({
      page_id: pageId,
      page_access_token: pageAccessToken,
      app_secret: appSecret,
      verify_token: verifyToken,
    });
    if (!validated.ok) {
      setCreateError(validated.message);
      setCreateFields(validated.fields);
      return;
    }

    setCreateError(null);
    setCreateFields({});
    createMessenger.mutate(validated.data, {
      onSuccess: () => {
        setPageId("");
        setPageAccessToken("");
        setAppSecret("");
        setVerifyToken("");
        setCreateSuccess(
          "Đã kết nối Facebook Messenger thành công. Hãy sao chép Webhook URL ở danh sách trên để cấu hình trên Meta.",
        );
      },
    });
  };

  return (
    <div className="admin-page">
      <h1>Kênh bán hàng</h1>

      {list.data && !credentialsConfigured && (
        <section className="channel-notice warn" role="alert">
          <strong>Máy chủ chưa cấu hình khóa mã hóa kênh.</strong> Thiếu biến môi trường{" "}
          <code>CHANNEL_CREDENTIALS_KEY</code> nên chưa thể kết nối mới hoặc xoay vòng token/secret Messenger.
        </section>
      )}

      <section className="stack" aria-labelledby="connected-channels">
        <h2 id="connected-channels">Các kênh đã kết nối</h2>
        {list.isPending && <p className="state">Đang tải…</p>}
        {list.isError && (
          <p className="error" role="alert">
            Không tải được danh sách kết nối kênh.
          </p>
        )}
        {list.data && items.length === 0 && <p className="muted">Chưa có kênh nào được kết nối.</p>}
        <ul className="plain stack">
          {items.map((conn) => (
            <ChannelCard
              key={conn.id}
              connection={conn}
              credentialsConfigured={credentialsConfigured}
            />
          ))}
        </ul>
      </section>

      <section className="card stack" aria-labelledby="connect-messenger">
        <h2 id="connect-messenger">Kết nối Facebook Messenger</h2>
        <p className="muted">
          Nhập thông tin từ Meta Developer App và Fanpage. Mọi token/secret được mã hóa trước khi lưu và không
          bao giờ hiển thị lại.
        </p>
        <form className="stack" onSubmit={submitMessenger} autoComplete="off">
          <label>
            Page ID
            <input
              type="text"
              autoComplete="off"
              maxLength={MAX_PAGE_ID_LENGTH}
              placeholder="vd: 109876543210123"
              value={pageId}
              onChange={(e) => {
                setPageId(e.target.value);
                clearCreateField("page_id");
              }}
            />
            {createFields.page_id && <small className="error">{createFields.page_id}</small>}
          </label>
          <label>
            Page Access Token
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={pageAccessToken}
              onChange={(e) => {
                setPageAccessToken(e.target.value);
                clearCreateField("page_access_token");
              }}
            />
            {createFields.page_access_token && (
              <small className="error">{createFields.page_access_token}</small>
            )}
          </label>
          <label>
            App Secret
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={appSecret}
              onChange={(e) => {
                setAppSecret(e.target.value);
                clearCreateField("app_secret");
              }}
            />
            {createFields.app_secret && <small className="error">{createFields.app_secret}</small>}
          </label>
          <label>
            Verify Token
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              placeholder="Chuỗi bí mật tối thiểu 8 ký tự dùng xác minh webhook"
              value={verifyToken}
              onChange={(e) => {
                setVerifyToken(e.target.value);
                clearCreateField("verify_token");
              }}
            />
            {createFields.verify_token && <small className="error">{createFields.verify_token}</small>}
          </label>
          {(createError || createMessenger.isError) && (
            <p className="error" role="alert">
              {createError ?? formatChannelError(createMessenger.error)}
            </p>
          )}
          {createSuccess && (
            <p className="channel-notice ok" role="status">
              {createSuccess}
            </p>
          )}
          <div className="row">
            <button type="submit" disabled={createMessenger.isPending}>
              {createMessenger.isPending ? "Đang kết nối…" : "Kết nối Messenger"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
