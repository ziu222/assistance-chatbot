# 03 — Channel Integrations (Webchat, Messenger, Zalo OA)

Atlas unifies **Webchat**, **Facebook Messenger**, and **Zalo OA** into a single inbox via `NormalizedChannelEvent` (inbound) and `outbound_deliveries` (outbound).

## 1. Webchat Widget & Standalone Chat Page

1. Open **Channels** (`Kênh bán hàng`) in the Admin UI as `owner` or `admin`.
2. Create a Webchat channel with your allowed website origins (e.g., `https://shop.vn`).
   - **Single-level wildcard opt-in:** Enable the wildcard checkbox to allow `https://*.shop.vn` (HTTPS only, single subdomain level). Review unused DNS records to avoid subdomain takeover risks.
   - **Passive embed health:** Once the widget iframe `/w/{public_key}` loads from an allowed origin, Atlas records `last_seen_origin` and `last_seen_at` passively (no IP/message logging, no server-side fetching / SSRF).
   - **Direct-access diagnostics:** Opening `/w/{public_key}` directly in a browser when the allowlist is empty or the `Referer` is not allowed displays a `403` diagnostic page (`frame-ancestors 'none'`) without leaking the configured allowlist to third-party sites.
   - **Standalone chat link (`/c/{public_key}`):** Copy the direct chat link for social bios, QR codes, or emails. It requires no `allowed_origins` and enforces `frame-ancestors 'none'` + `X-Frame-Options: DENY`.
3. Follow the platform-specific installation guide in [docs/embed/README.md](../embed/README.md) (WordPress, Haravan, Sapo, Shopify, Wix, Webflow, HTML/SPA).

## 2. Facebook Messenger & Zalo OA

1. Set a 32-byte Fernet encryption key in `CHANNEL_CREDENTIALS_KEY`:
   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. Connect your Facebook Page or Zalo OA in **Channels** — credentials are encrypted at rest with Fernet and never returned in API responses.
3. Copy the displayed Webhook URL (`/webhooks/messenger` or `/webhooks/zalo`) into the Meta Developer App or Zalo OA Developer portal. All inbound webhooks verify cryptographic signatures (HMAC-SHA256 / MAC) before ingestion.
