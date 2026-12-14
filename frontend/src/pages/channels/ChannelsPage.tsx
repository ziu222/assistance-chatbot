import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  useChannels,
  useCreateMarketplaceChannel,
  useCreateMessengerChannel,
  useCreateWebchatChannel,
  useCreateZaloChannel,
  useUpdateChannel,
  type ChannelConnection,
  type CreateMarketplaceChannelInput,
} from "../../entities/channel/api";
import {
  MAX_PAGE_ID_LENGTH,
  MAX_SECRET_LENGTH,
  buildEmbedSnippet,
  buildStandaloneChatUrl,
  formatChannelError,
  formatEmbedHealth,
  parseOriginsInput,
  validateMessengerCreate,
  validateMessengerRotate,
  validateZaloCreate,
  validateZaloRotate,
  type MessengerField,
  type ZaloField,
} from "../../entities/channel/form";
import { channelLabel } from "../../entities/conversation/channel";
import { useI18n } from "../../shared/i18n";

function ChannelCard({
  connection,
  credentialsConfigured,
  publicOrigin,
}: {
  connection: ChannelConnection;
  credentialsConfigured: boolean;
  publicOrigin: string;
}) {
  const toggleStatus = useUpdateChannel();
  const rotateSecrets = useUpdateChannel();
  const updateWebchat = useUpdateChannel();
  const [copied, setCopied] = useState(false);
  const [copiedEmbed, setCopiedEmbed] = useState(false);
  const [copiedChatUrl, setCopiedChatUrl] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const copyTimer = useRef<number | null>(null);

  const [editingWidget, setEditingWidget] = useState(false);
  const [originsText, setOriginsText] = useState((connection.allowed_origins ?? []).join("\n"));
  const [allowWildcard, setAllowWildcard] = useState(Boolean(connection.allow_wildcard));
  const [greeting, setGreeting] = useState(connection.public_config?.greeting ?? "");
  const [privacyUrl, setPrivacyUrl] = useState(connection.public_config?.privacy_url ?? "");
  const [widgetError, setWidgetError] = useState<string | null>(null);
  const [widgetSuccess, setWidgetSuccess] = useState<string | null>(null);

  const [rotating, setRotating] = useState(false);
  const [pageAccessToken, setPageAccessToken] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [verifyToken, setVerifyToken] = useState("");
  const [zaloAppId, setZaloAppId] = useState("");
  const [zaloSecretKey, setZaloSecretKey] = useState("");
  const [zaloAccessToken, setZaloAccessToken] = useState("");
  const [zaloRefreshToken, setZaloRefreshToken] = useState("");
  const [rotateError, setRotateError] = useState<string | null>(null);
  const [rotateFields, setRotateFields] = useState<
    Partial<Record<MessengerField | ZaloField, string>>
  >({});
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
    setZaloAppId("");
    setZaloSecretKey("");
    setZaloAccessToken("");
    setZaloRefreshToken("");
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

    if (connection.provider === "zalo_oa") {
      const validated = validateZaloRotate({
        app_id: zaloAppId,
        oa_secret_key: zaloSecretKey,
        access_token: zaloAccessToken,
        refresh_token: zaloRefreshToken,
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
            setRotateSuccess("Đã cập nhật token/secret Zalo OA mới (được mã hóa trên máy chủ).");
          },
        },
      );
      return;
    }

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
  const isZalo = connection.provider === "zalo_oa";
  const canRotate = isMessenger || isZalo;
  const nextStatus = connection.status === "active" ? "disabled" : "active";
  const busy = toggleStatus.isPending || rotateSecrets.isPending;
  const embedHealth = formatEmbedHealth(connection.last_seen_origin, connection.last_seen_at);
  const standaloneChatUrl =
    connection.provider === "webchat" && connection.public_key
      ? (connection.chat_url ?? buildStandaloneChatUrl(publicOrigin, connection.public_key))
      : null;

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
            <dt className="muted">Tên miền được phép</dt>
            <dd>{(connection.allowed_origins ?? []).join(", ") || "Chưa cấu hình"}</dd>
            <dt className="muted">Tín hiệu nhúng</dt>
            <dd>
              <span className={embedHealth.seen ? "" : "muted"}>{embedHealth.text}</span>
            </dd>
            {standaloneChatUrl && (
              <>
                <dt className="muted">Link chat trực tiếp</dt>
                <dd className="row">
                  <code>{standaloneChatUrl}</code>
                  <button
                    type="button"
                    className="link"
                    onClick={async () => {
                      await navigator.clipboard?.writeText(standaloneChatUrl);
                      setCopiedChatUrl(true);
                      setTimeout(() => setCopiedChatUrl(false), 2000);
                    }}
                  >
                    {copiedChatUrl ? "Đã sao chép" : "Sao chép link chat"}
                  </button>
                  <a
                    href={standaloneChatUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="link"
                  >
                    Mở trang chat
                  </a>
                </dd>
              </>
            )}
            {connection.public_key && (
              <>
                <dt className="muted">Mã nhúng</dt>
                <dd className="row">
                  <code>{buildEmbedSnippet(publicOrigin, connection.public_key)}</code>
                  <button
                    type="button"
                    className="link"
                    onClick={async () => {
                      if (!connection.public_key) return;
                      await navigator.clipboard?.writeText(
                        buildEmbedSnippet(publicOrigin, connection.public_key),
                      );
                      setCopiedEmbed(true);
                      setTimeout(() => setCopiedEmbed(false), 2000);
                    }}
                  >
                    {copiedEmbed ? "Đã sao chép" : "Sao chép mã nhúng"}
                  </button>
                </dd>
              </>
            )}
          </>
        ) : (
          <>
            <dt className="muted">
              {isMessenger ? "Page ID" : isZalo ? "OA ID" : "Mã tài khoản"}
            </dt>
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

      {!isExternal && (
        <div className="stack">
          <div className="row">
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setWidgetError(null);
                setWidgetSuccess(null);
                setOriginsText((connection.allowed_origins ?? []).join("\n"));
                setAllowWildcard(Boolean(connection.allow_wildcard));
                setGreeting(connection.public_config?.greeting ?? "");
                setPrivacyUrl(connection.public_config?.privacy_url ?? "");
                setEditingWidget((v) => !v);
              }}
            >
              {editingWidget ? "Đóng cấu hình Widget" : "Cấu hình Widget"}
            </button>
          </div>
          {widgetSuccess && (
            <p className="channel-notice ok" role="status">
              {widgetSuccess}
            </p>
          )}
          {editingWidget && (
            <form
              className="channel-rotate stack"
              onSubmit={(e) => {
                e.preventDefault();
                setWidgetSuccess(null);
                const parsed = parseOriginsInput(originsText, { allowWildcard });
                if (!parsed.ok) {
                  setWidgetError(parsed.message);
                  return;
                }
                if (privacyUrl.trim() && !privacyUrl.trim().startsWith("https://")) {
                  setWidgetError("Link chính sách bảo mật phải bắt đầu bằng https://.");
                  return;
                }
                setWidgetError(null);
                updateWebchat.mutate(
                  {
                    id: connection.id,
                    allowed_origins: parsed.origins,
                    allow_wildcard: allowWildcard,
                    greeting: greeting.trim(),
                    privacy_url: privacyUrl.trim(),
                  },
                  {
                    onSuccess: () => {
                      setEditingWidget(false);
                      setWidgetSuccess("Đã cập nhật cấu hình Widget Webchat.");
                    },
                  },
                );
              }}
            >
              <label>
                Tên miền được phép nhúng (mỗi dòng một tên miền)
                <textarea
                  rows={3}
                  value={originsText}
                  placeholder={"https://shop.vn\nhttp://localhost:5500"}
                  onChange={(e) => setOriginsText(e.target.value)}
                />
              </label>
              <label className="row">
                <input
                  type="checkbox"
                  checked={allowWildcard}
                  onChange={(e) => setAllowWildcard(e.target.checked)}
                />
                <span>Cho phép wildcard subdomain một cấp (vd: https://*.shop.vn)</span>
              </label>
              {allowWildcard && (
                <p className="channel-notice warn" role="note">
                  <strong>Cảnh báo bảo mật:</strong> Mọi subdomain một cấp dưới tên miền wildcard đều có thể
                  nhúng widget. Hãy kiểm tra và xóa các bản ghi DNS cũ không dùng để tránh rủi ro{" "}
                  <em>subdomain takeover</em>.
                </p>
              )}
              <label>
                Lời chào mở đầu trên widget (tùy chọn)
                <input
                  value={greeting}
                  maxLength={300}
                  placeholder="Vd: Chào bạn! Shop có thể hỗ trợ gì ạ?"
                  onChange={(e) => setGreeting(e.target.value)}
                />
              </label>
              <label>
                Link chính sách bảo mật (HTTPS, tùy chọn)
                <input
                  type="url"
                  value={privacyUrl}
                  maxLength={500}
                  placeholder="https://shop.vn/privacy"
                  onChange={(e) => setPrivacyUrl(e.target.value)}
                />
              </label>
              {(widgetError || updateWebchat.isError) && (
                <p className="error" role="alert">
                  {widgetError ?? formatChannelError(updateWebchat.error)}
                </p>
              )}
              <div className="row">
                <button type="submit" disabled={updateWebchat.isPending}>
                  {updateWebchat.isPending ? "Đang lưu…" : "Lưu cấu hình Widget"}
                </button>
              </div>
            </form>
          )}
        </div>
      )}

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
          {canRotate && (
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

      {rotating && canRotate && (
        <form className="channel-rotate stack" onSubmit={submitRotate} autoComplete="off">
          <p className="muted">
            Chỉ nhập các trường muốn đổi; ô để trống sẽ giữ nguyên giá trị đang mã hóa trên máy chủ.
          </p>
          {!credentialsConfigured && (
            <p className="channel-notice warn" role="status">
              Máy chủ chưa cấu hình <code>CHANNEL_CREDENTIALS_KEY</code> nên chưa thể lưu token mới.
            </p>
          )}
          {isZalo ? (
            <>
              <label>
                App ID mới
                <input
                  type="text"
                  autoComplete="off"
                  maxLength={MAX_PAGE_ID_LENGTH}
                  placeholder="Để trống nếu giữ nguyên"
                  value={zaloAppId}
                  onChange={(e) => {
                    setZaloAppId(e.target.value);
                    setRotateError(null);
                    rotateSecrets.reset();
                    setRotateFields((f) => ({ ...f, app_id: undefined }));
                  }}
                />
                {rotateFields.app_id && <small className="error">{rotateFields.app_id}</small>}
              </label>
              <label>
                OA Secret Key mới
                <input
                  type="password"
                  autoComplete="new-password"
                  maxLength={MAX_SECRET_LENGTH}
                  placeholder="Để trống nếu giữ nguyên"
                  value={zaloSecretKey}
                  onChange={(e) => {
                    setZaloSecretKey(e.target.value);
                    setRotateError(null);
                    rotateSecrets.reset();
                    setRotateFields((f) => ({ ...f, oa_secret_key: undefined }));
                  }}
                />
                {rotateFields.oa_secret_key && (
                  <small className="error">{rotateFields.oa_secret_key}</small>
                )}
              </label>
              <label>
                Access Token mới
                <input
                  type="password"
                  autoComplete="new-password"
                  maxLength={MAX_SECRET_LENGTH}
                  placeholder="Để trống nếu giữ nguyên"
                  value={zaloAccessToken}
                  onChange={(e) => {
                    setZaloAccessToken(e.target.value);
                    setRotateError(null);
                    rotateSecrets.reset();
                    setRotateFields((f) => ({ ...f, access_token: undefined }));
                  }}
                />
                {rotateFields.access_token && (
                  <small className="error">{rotateFields.access_token}</small>
                )}
              </label>
              <label>
                Refresh Token mới
                <input
                  type="password"
                  autoComplete="new-password"
                  maxLength={MAX_SECRET_LENGTH}
                  placeholder="Để trống nếu giữ nguyên"
                  value={zaloRefreshToken}
                  onChange={(e) => {
                    setZaloRefreshToken(e.target.value);
                    setRotateError(null);
                    rotateSecrets.reset();
                    setRotateFields((f) => ({ ...f, refresh_token: undefined }));
                  }}
                />
                {rotateFields.refresh_token && (
                  <small className="error">{rotateFields.refresh_token}</small>
                )}
              </label>
            </>
          ) : (
            <>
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
                {rotateFields.verify_token && (
                  <small className="error">{rotateFields.verify_token}</small>
                )}
              </label>
            </>
          )}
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

/** Màn hình quản lý kết nối kênh bán hàng (O5): xem, bật/tắt, xoay vòng token, kết nối Messenger & Zalo OA. */
export function ChannelsPage({ canManage }: { canManage: boolean }) {
  const { t } = useI18n();
  const list = useChannels(canManage);
  const createMessenger = useCreateMessengerChannel();
  const createZalo = useCreateZaloChannel();

  const [pageId, setPageId] = useState("");
  const [pageAccessToken, setPageAccessToken] = useState("");
  const [appSecret, setAppSecret] = useState("");
  const [verifyToken, setVerifyToken] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [createFields, setCreateFields] = useState<Partial<Record<MessengerField, string>>>({});
  const [createSuccess, setCreateSuccess] = useState<string | null>(null);

  const [zaloOaId, setZaloOaId] = useState("");
  const [zaloAppId, setZaloAppId] = useState("");
  const [zaloSecretKey, setZaloSecretKey] = useState("");
  const [zaloAccessToken, setZaloAccessToken] = useState("");
  const [zaloRefreshToken, setZaloRefreshToken] = useState("");
  const [zaloError, setZaloError] = useState<string | null>(null);
  const [zaloFields, setZaloFields] = useState<Partial<Record<ZaloField, string>>>({});
  const [zaloSuccess, setZaloSuccess] = useState<string | null>(null);

  if (!canManage) {
    return (
      <div className="admin-page">
        <h1>{t.channels.title}</h1>
        <section className="card" role="alert">
          <p className="muted">{t.channels.noPermission}</p>
        </section>
      </div>
    );
  }

  const credentialsConfigured = list.data?.credentials_configured ?? true;
  const publicOrigin = list.data?.public_origin ?? window.location.origin;
  const items = list.data?.items ?? [];
  const createWebchat = useCreateWebchatChannel();
  const [newOrigins, setNewOrigins] = useState("");
  const [newAllowWildcard, setNewAllowWildcard] = useState(false);
  const [newGreeting, setNewGreeting] = useState("");
  const [newPrivacyUrl, setNewPrivacyUrl] = useState("");
  const [webchatError, setWebchatError] = useState<string | null>(null);
  const [webchatSuccess, setWebchatSuccess] = useState<string | null>(null);

  const submitWebchat = (e: FormEvent) => {
    e.preventDefault();
    setWebchatSuccess(null);
    createWebchat.reset();
    const parsed = parseOriginsInput(newOrigins, { allowWildcard: newAllowWildcard });
    if (!parsed.ok) {
      setWebchatError(parsed.message);
      return;
    }
    if (newPrivacyUrl.trim() && !newPrivacyUrl.trim().startsWith("https://")) {
      setWebchatError("Link chính sách bảo mật phải bắt đầu bằng https://.");
      return;
    }
    setWebchatError(null);
    createWebchat.mutate(
      {
        allowed_origins: parsed.origins,
        allow_wildcard: newAllowWildcard,
        greeting: newGreeting.trim() || undefined,
        privacy_url: newPrivacyUrl.trim() || undefined,
      },
      {
        onSuccess: () => {
          setNewOrigins("");
          setNewAllowWildcard(false);
          setNewGreeting("");
          setNewPrivacyUrl("");
          setWebchatSuccess("Đã tạo Widget Webchat mới. Sao chép mã nhúng ở danh sách trên để gắn vào website.");
        },
      },
    );
  };

  const clearCreateField = (field: MessengerField) => {
    setCreateError(null);
    setCreateSuccess(null);
    createMessenger.reset();
    setCreateFields((prev) => ({ ...prev, [field]: undefined }));
  };

  const clearZaloField = (field: ZaloField) => {
    setZaloError(null);
    setZaloSuccess(null);
    createZalo.reset();
    setZaloFields((prev) => ({ ...prev, [field]: undefined }));
  };

  const submitZalo = (e: FormEvent) => {
    e.preventDefault();
    setZaloSuccess(null);
    createZalo.reset();

    const validated = validateZaloCreate({
      oa_id: zaloOaId,
      app_id: zaloAppId,
      oa_secret_key: zaloSecretKey,
      access_token: zaloAccessToken,
      refresh_token: zaloRefreshToken,
    });
    if (!validated.ok) {
      setZaloError(validated.message);
      setZaloFields(validated.fields);
      return;
    }

    setZaloError(null);
    setZaloFields({});
    createZalo.mutate(validated.data, {
      onSuccess: () => {
        setZaloOaId("");
        setZaloAppId("");
        setZaloSecretKey("");
        setZaloAccessToken("");
        setZaloRefreshToken("");
        setZaloSuccess(
          "Đã kết nối Zalo OA thành công. Hãy sao chép Webhook URL (/webhooks/zalo) ở danh sách trên để cấu hình trên Zalo Developer.",
        );
      },
    });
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
      <h1>{t.channels.title}</h1>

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
              publicOrigin={publicOrigin}
            />
          ))}
        </ul>
      </section>

      <section className="card stack" aria-labelledby="create-webchat">
        <h2 id="create-webchat">Tạo Widget Webchat mới</h2>
        <p className="muted">
          Tạo widget chat nhúng trên website riêng của shop và giới hạn tên miền được phép nhúng (CSP <code>frame-ancestors</code>).
        </p>
        <form className="stack" onSubmit={submitWebchat}>
          <label>
            Tên miền được phép nhúng (mỗi dòng một tên miền)
            <textarea
              rows={3}
              placeholder={"https://shop.vn\nhttp://localhost:5500"}
              value={newOrigins}
              onChange={(e) => setNewOrigins(e.target.value)}
            />
          </label>
          <label className="row">
            <input
              type="checkbox"
              checked={newAllowWildcard}
              onChange={(e) => setNewAllowWildcard(e.target.checked)}
            />
            <span>Cho phép wildcard subdomain một cấp (vd: https://*.shop.vn)</span>
          </label>
          {newAllowWildcard && (
            <p className="channel-notice warn" role="note">
              <strong>Cảnh báo bảo mật:</strong> Mọi subdomain một cấp dưới tên miền wildcard đều có thể
              nhúng widget. Hãy kiểm tra và xóa các bản ghi DNS cũ không dùng để tránh rủi ro{" "}
              <em>subdomain takeover</em>.
            </p>
          )}
          <label>
            Lời chào mở đầu trên widget (tùy chọn)
            <input
              value={newGreeting}
              maxLength={300}
              placeholder="Vd: Chào bạn! Shop có thể hỗ trợ gì ạ?"
              onChange={(e) => setNewGreeting(e.target.value)}
            />
          </label>
          <label>
            Link chính sách bảo mật (HTTPS, tùy chọn)
            <input
              type="url"
              value={newPrivacyUrl}
              maxLength={500}
              placeholder="https://shop.vn/privacy"
              onChange={(e) => setNewPrivacyUrl(e.target.value)}
            />
          </label>
          {(webchatError || createWebchat.isError) && (
            <p className="error" role="alert">
              {webchatError ?? formatChannelError(createWebchat.error)}
            </p>
          )}
          {webchatSuccess && (
            <p className="channel-notice ok" role="status">
              {webchatSuccess}
            </p>
          )}
          <div className="row">
            <button type="submit" disabled={createWebchat.isPending}>
              {createWebchat.isPending ? "Đang tạo…" : "Tạo Widget Webchat"}
            </button>
          </div>
        </form>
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

      <section className="card stack" aria-labelledby="connect-zalo">
        <h2 id="connect-zalo">Kết nối Zalo OA</h2>
        <p className="muted">
          Nhập thông tin từ Zalo Official Account và Zalo Developer App. Mọi token/secret được mã hóa
          trước khi lưu và không bao giờ hiển thị lại.
        </p>
        <form className="stack" onSubmit={submitZalo} autoComplete="off">
          <label>
            OA ID
            <input
              type="text"
              autoComplete="off"
              maxLength={MAX_PAGE_ID_LENGTH}
              placeholder="vd: 3829104756123"
              value={zaloOaId}
              onChange={(e) => {
                setZaloOaId(e.target.value);
                clearZaloField("oa_id");
              }}
            />
            {zaloFields.oa_id && <small className="error">{zaloFields.oa_id}</small>}
          </label>
          <label>
            App ID
            <input
              type="text"
              autoComplete="off"
              maxLength={MAX_PAGE_ID_LENGTH}
              placeholder="vd: 998877665544"
              value={zaloAppId}
              onChange={(e) => {
                setZaloAppId(e.target.value);
                clearZaloField("app_id");
              }}
            />
            {zaloFields.app_id && <small className="error">{zaloFields.app_id}</small>}
          </label>
          <label>
            OA Secret Key
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={zaloSecretKey}
              onChange={(e) => {
                setZaloSecretKey(e.target.value);
                clearZaloField("oa_secret_key");
              }}
            />
            {zaloFields.oa_secret_key && (
              <small className="error">{zaloFields.oa_secret_key}</small>
            )}
          </label>
          <label>
            Access Token
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={zaloAccessToken}
              onChange={(e) => {
                setZaloAccessToken(e.target.value);
                clearZaloField("access_token");
              }}
            />
            {zaloFields.access_token && (
              <small className="error">{zaloFields.access_token}</small>
            )}
          </label>
          <label>
            Refresh Token
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={zaloRefreshToken}
              onChange={(e) => {
                setZaloRefreshToken(e.target.value);
                clearZaloField("refresh_token");
              }}
            />
            {zaloFields.refresh_token && (
              <small className="error">{zaloFields.refresh_token}</small>
            )}
          </label>
          {(zaloError || createZalo.isError) && (
            <p className="error" role="alert">
              {zaloError ?? formatChannelError(createZalo.error)}
            </p>
          )}
          {zaloSuccess && (
            <p className="channel-notice ok" role="status">
              {zaloSuccess}
            </p>
          )}
          <div className="row">
            <button type="submit" disabled={createZalo.isPending}>
              {createZalo.isPending ? "Đang kết nối…" : "Kết nối Zalo OA"}
            </button>
          </div>
        </form>
      </section>
      <MarketplaceConnectCard />
    </div>
  );
}

function MarketplaceConnectCard() {
  const createMkt = useCreateMarketplaceChannel();
  const [provider, setProvider] = useState<CreateMarketplaceChannelInput["provider"]>("shopee");
  const [env, setEnv] = useState<"sandbox" | "live">("sandbox");
  const [externalId, setExternalId] = useState("");
  const [partnerId, setPartnerId] = useState("");
  const [appKey, setAppKey] = useState("");
  const [shopCipher, setShopCipher] = useState("");
  const [signingSecret, setSigningSecret] = useState("");
  const [accessToken, setAccessToken] = useState("");
  const [refreshToken, setRefreshToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    setNotice(null);
    createMkt.mutate(
      {
        provider,
        env,
        external_account_id: externalId.trim(),
        signing_secret: signingSecret.trim(),
        access_token: accessToken.trim(),
        refresh_token: refreshToken.trim() || undefined,
        partner_id: provider === "shopee" ? partnerId.trim() || undefined : undefined,
        app_key: provider === "tiktok" ? appKey.trim() || undefined : undefined,
        shop_cipher: provider === "tiktok" ? shopCipher.trim() || undefined : undefined,
      },
      {
        onSuccess: (created) => {
          setExternalId("");
          setSigningSecret("");
          setAccessToken("");
          setRefreshToken("");
          setNotice(
            `Đã kết nối ${channelLabel(created.provider)} (${env}). Webhook: ${created.webhook_url ?? "—"}`,
          );
        },
      },
    );
  };

  const isPancake = provider.startsWith("pancake_");

  return (
    <section className="card stack" aria-labelledby="connect-marketplace">
      <h2 id="connect-marketplace">Kết nối sàn TMĐT &amp; Aggregator (Shopee / TikTok / Pancake)</h2>
      <p className="muted">
        Mọi kênh sàn mặc định chạy ở chế độ <strong>Learning</strong> (nhân viên duyệt nháp 1 chạm), tự chặn link ngoài domain sàn và chống lặp 24h Shopee.
      </p>
      <form className="stack" onSubmit={onSubmit}>
        <div className="row">
          <label>
            Adapter kênh
            <select
              value={provider}
              onChange={(e) => setProvider(e.target.value as CreateMarketplaceChannelInput["provider"])}
            >
              <option value="shopee">Shopee Direct (v2.sellerchat)</option>
              <option value="tiktok">TikTok Shop Direct (Customer Service v2)</option>
              <option value="pancake_shopee">Pancake Bridge · Shopee</option>
              <option value="pancake_tiktok">Pancake Bridge · TikTok Shop</option>
            </select>
          </label>
          <label>
            Môi trường
            <select value={env} onChange={(e) => setEnv(e.target.value as "sandbox" | "live")}>
              <option value="sandbox">Sandbox (test dev)</option>
              <option value="live">Live (sản xuất)</option>
            </select>
          </label>
        </div>
        <label>
          {isPancake ? "Pancake Page ID" : "Shop ID"}
          <input
            type="text"
            autoComplete="off"
            required
            maxLength={MAX_PAGE_ID_LENGTH}
            placeholder={isPancake ? "vd: pk_page_123" : "vd: 123456"}
            value={externalId}
            onChange={(e) => setExternalId(e.target.value)}
          />
        </label>
        {provider === "shopee" && (
          <label>
            Partner ID
            <input
              type="text"
              autoComplete="off"
              maxLength={MAX_PAGE_ID_LENGTH}
              value={partnerId}
              onChange={(e) => setPartnerId(e.target.value)}
            />
          </label>
        )}
        {provider === "tiktok" && (
          <div className="row">
            <label>
              App Key
              <input
                type="text"
                autoComplete="off"
                maxLength={MAX_PAGE_ID_LENGTH}
                value={appKey}
                onChange={(e) => setAppKey(e.target.value)}
              />
            </label>
            <label>
              Shop Cipher
              <input
                type="text"
                autoComplete="off"
                maxLength={MAX_PAGE_ID_LENGTH}
                value={shopCipher}
                onChange={(e) => setShopCipher(e.target.value)}
              />
            </label>
          </div>
        )}
        <label>
          {provider === "shopee"
            ? "Partner Key (HMAC)"
            : provider === "tiktok"
              ? "App Secret (HMAC)"
              : "Pancake Webhook Secret (HMAC)"}
          <input
            type="password"
            autoComplete="new-password"
            required
            maxLength={MAX_SECRET_LENGTH}
            value={signingSecret}
            onChange={(e) => setSigningSecret(e.target.value)}
          />
        </label>
        <label>
          {isPancake ? "Page Access Token" : "Access Token"}
          <input
            type="password"
            autoComplete="new-password"
            required
            maxLength={MAX_SECRET_LENGTH}
            value={accessToken}
            onChange={(e) => setAccessToken(e.target.value)}
          />
        </label>
        {!isPancake && (
          <label>
            Refresh Token (tuỳ chọn)
            <input
              type="password"
              autoComplete="new-password"
              maxLength={MAX_SECRET_LENGTH}
              value={refreshToken}
              onChange={(e) => setRefreshToken(e.target.value)}
            />
          </label>
        )}
        {createMkt.isError && (
          <p className="error" role="alert">
            {formatChannelError(createMkt.error)}
          </p>
        )}
        {notice && (
          <p className="channel-notice ok" role="status">
            {notice}
          </p>
        )}
        <div className="row">
          <button type="submit" disabled={createMkt.isPending}>
            {createMkt.isPending ? "Đang kết nối…" : "Kết nối kênh sàn"}
          </button>
        </div>
      </form>
    </section>
  );
}
