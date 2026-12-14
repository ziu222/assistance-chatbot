"""Outbound chat delivery senders for Shopee, TikTok Shop, and Pancake Bridge (Phase B7).

Never logs tokens, secrets, or message contents. Handles marketplace-specific errors:
- Shopee: `error_business` (24h duplicate reply -> non-retryable), `shop_bound_subaccount`
  (Chat Distribution enabled on sub-account -> non-retryable), `error_auth` -> non-retryable,
  HTTP 429/5xx -> retryable with exponential backoff.
- TikTok: v2 HMAC-SHA256 signed request, auth expiry -> non-retryable, 429/5xx -> retryable.
- Pancake: `POST /pages/{page_id}/conversations/{conversation_id}/messages` (`reply_inbox`).
"""

from __future__ import annotations

import json
import time
from urllib.parse import quote

import httpx

from app.modules.knowledge.domain.marketplace import sign_shopee_shop, sign_tiktok_v2
from app.modules.outbound.domain.delivery import DeliveryOutcome, classify_http_status

_SEND_TIMEOUT_SECONDS = 10.0

SHOPEE_SUBACCOUNT_ERROR = "shopee_subaccount_bound"
SHOPEE_DUPLICATE_ERROR = "shopee_duplicate_reply"
PROVIDER_AUTH_EXPIRED_ERROR = "provider_auth_expired"


def _split_scoped_recipient(recipient_id: str) -> tuple[str, str]:
    """Decode `<conversation_id>:<buyer_id>` or fall back to `(recipient_id, recipient_id)`."""
    if ":" in recipient_id:
        conv_id, buyer_id = recipient_id.split(":", 1)
        if conv_id and buyer_id:
            return conv_id, buyer_id
    return recipient_id, recipient_id


class ShopeeChatSender:
    """Direct Official Shopee Seller Chat v2 (`POST /api/v2/sellerchat/send_message`)."""

    def __init__(
        self,
        api_base_url: str = "https://partner.shopeemobile.com",
        sandbox_base_url: str = "https://partner.test-stable.shopeemobile.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._live_base = api_base_url.rstrip("/")
        self._sandbox_base = sandbox_base_url.rstrip("/")
        self._client = client

    async def send_marketplace(
        self,
        *,
        env: str,
        shop_id: str,
        partner_id: str,
        partner_key: str,
        access_token: str,
        recipient_id: str,
        text: str,
    ) -> DeliveryOutcome:
        conv_id, buyer_id = _split_scoped_recipient(recipient_id)
        path = "/api/v2/sellerchat/send_message"
        ts = int(time.time())
        sign = sign_shopee_shop(partner_id, path, ts, access_token, shop_id, partner_key)
        base = self._sandbox_base if env == "sandbox" else self._live_base
        url = f"{base}{path}"
        params = {
            "partner_id": partner_id,
            "timestamp": ts,
            "access_token": access_token,
            "shop_id": shop_id,
            "sign": sign,
        }
        payload = {
            "to_id": int(buyer_id) if buyer_id.isdigit() else buyer_id,
            "conversation_id": conv_id,
            "message_type": "text",
            "content": {"text": text},
        }
        try:
            if self._client is not None:
                resp = await self._client.post(
                    url, params=params, json=payload, timeout=_SEND_TIMEOUT_SECONDS
                )
            else:
                async with httpx.AsyncClient(timeout=_SEND_TIMEOUT_SECONDS) as client:
                    resp = await client.post(url, params=params, json=payload)
        except httpx.HTTPError as exc:
            return DeliveryOutcome(ok=False, retryable=True, error=type(exc).__name__)

        if not (200 <= resp.status_code < 300):
            return classify_http_status(resp.status_code, resp.text)

        try:
            body = resp.json()
        except ValueError:
            return DeliveryOutcome(ok=False, retryable=True, error="shopee_invalid_json")

        err = str(body.get("error") or "").strip().lower()
        if not err:
            resp_obj = body.get("response") if isinstance(body.get("response"), dict) else {}
            pmid = str(resp_obj.get("message_id") or "") or None
            return DeliveryOutcome(ok=True, retryable=False, provider_message_id=pmid)

        if "auth" in err or "token" in err:
            return DeliveryOutcome(ok=False, retryable=False, error=PROVIDER_AUTH_EXPIRED_ERROR)
        if "subaccount" in err or "chat_distribution" in err:
            return DeliveryOutcome(ok=False, retryable=False, error=SHOPEE_SUBACCOUNT_ERROR)
        if err == "error_business":
            return DeliveryOutcome(ok=False, retryable=False, error=SHOPEE_DUPLICATE_ERROR)
        if "rate" in err or "limit" in err:
            return DeliveryOutcome(ok=False, retryable=True, error=f"shopee:{err}")
        return DeliveryOutcome(ok=False, retryable=False, error=f"shopee:{err}")


class TikTokChatSender:
    """Direct Official TikTok Shop Customer Service API v2."""

    def __init__(
        self,
        api_base_url: str = "https://open-api.tiktokglobalshop.com",
        sandbox_base_url: str = "https://open-api-sandbox.tiktokglobalshop.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._live_base = api_base_url.rstrip("/")
        self._sandbox_base = sandbox_base_url.rstrip("/")
        self._client = client

    async def send_marketplace(
        self,
        *,
        env: str,
        app_key: str,
        app_secret: str,
        shop_cipher: str,
        access_token: str,
        recipient_id: str,
        text: str,
    ) -> DeliveryOutcome:
        conv_id, _ = _split_scoped_recipient(recipient_id)
        safe_conv_id = quote(conv_id, safe="")
        path = f"/customer_service/202309/conversations/{safe_conv_id}/messages"
        ts = int(time.time())
        body_payload = {
            "type": "TEXT",
            "content": json.dumps({"content": text}, ensure_ascii=False),
        }
        raw_body = json.dumps(body_payload, separators=(",", ":"), ensure_ascii=False)
        params = {
            "app_key": app_key,
            "timestamp": str(ts),
            "shop_cipher": shop_cipher,
        }
        sign = sign_tiktok_v2(path, params, raw_body, app_secret)
        params["sign"] = sign

        base = self._sandbox_base if env == "sandbox" else self._live_base
        url = f"{base}{path}"
        headers = {
            "x-tts-access-token": access_token,
            "content-type": "application/json",
        }
        try:
            if self._client is not None:
                resp = await self._client.post(
                    url,
                    params=params,
                    headers=headers,
                    content=raw_body.encode("utf-8"),
                    timeout=_SEND_TIMEOUT_SECONDS,
                )
            else:
                async with httpx.AsyncClient(timeout=_SEND_TIMEOUT_SECONDS) as client:
                    resp = await client.post(
                        url,
                        params=params,
                        headers=headers,
                        content=raw_body.encode("utf-8"),
                    )
        except httpx.HTTPError as exc:
            return DeliveryOutcome(ok=False, retryable=True, error=type(exc).__name__)

        if not (200 <= resp.status_code < 300):
            return classify_http_status(resp.status_code, resp.text)

        try:
            body = resp.json()
        except ValueError:
            return DeliveryOutcome(ok=False, retryable=True, error="tiktok_invalid_json")

        code = body.get("code")
        if code == 0:
            data = body.get("data") if isinstance(body.get("data"), dict) else {}
            pmid = str(data.get("message_id") or "") or None
            return DeliveryOutcome(ok=True, retryable=False, provider_message_id=pmid)
        msg = str(body.get("message") or "").lower()
        if "token" in msg or "auth" in msg or code in (105002, 105004):
            return DeliveryOutcome(ok=False, retryable=False, error=PROVIDER_AUTH_EXPIRED_ERROR)
        if code == 429 or "rate" in msg:
            return DeliveryOutcome(ok=False, retryable=True, error=f"tiktok_rate_limit:{code}")
        return DeliveryOutcome(ok=False, retryable=False, error=f"tiktok_error:{code}")


class PancakeChatSender:
    """Pancake Public API Bridge (`POST /pages/{page_id}/conversations/{conv_id}/messages`)."""

    def __init__(
        self,
        api_base_url: str = "https://pages.fm/api/public_api/v1",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_base = api_base_url.rstrip("/")
        self._client = client

    async def send_marketplace(
        self,
        *,
        page_id: str,
        page_access_token: str,
        recipient_id: str,
        text: str,
    ) -> DeliveryOutcome:
        conv_id, _ = _split_scoped_recipient(recipient_id)
        safe_page_id = quote(page_id, safe="")
        safe_conv_id = quote(conv_id, safe="")
        url = f"{self._api_base}/pages/{safe_page_id}/conversations/{safe_conv_id}/messages"
        params = {"page_access_token": page_access_token}
        payload = {"action": "reply_inbox", "message": text}
        try:
            if self._client is not None:
                resp = await self._client.post(
                    url, params=params, json=payload, timeout=_SEND_TIMEOUT_SECONDS
                )
            else:
                async with httpx.AsyncClient(timeout=_SEND_TIMEOUT_SECONDS) as client:
                    resp = await client.post(url, params=params, json=payload)
        except httpx.HTTPError as exc:
            return DeliveryOutcome(ok=False, retryable=True, error=type(exc).__name__)

        if not (200 <= resp.status_code < 300):
            if resp.status_code in (401, 403):
                return DeliveryOutcome(ok=False, retryable=False, error=PROVIDER_AUTH_EXPIRED_ERROR)
            return classify_http_status(resp.status_code, resp.text)

        try:
            body = resp.json()
        except ValueError:
            return DeliveryOutcome(ok=True, retryable=False, provider_message_id=None)

        if isinstance(body, dict) and body.get("success") is False:
            err = str(body.get("message") or "pancake_error")
            if "token" in err.lower() or "auth" in err.lower():
                return DeliveryOutcome(ok=False, retryable=False, error=PROVIDER_AUTH_EXPIRED_ERROR)
            return DeliveryOutcome(ok=False, retryable=False, error=f"pancake:{err[:120]}")

        pmid = None
        if isinstance(body, dict):
            data = body.get("data")
            if isinstance(data, dict) and data.get("id"):
                pmid = str(data["id"])
            elif body.get("id"):
                pmid = str(body["id"])
        return DeliveryOutcome(ok=True, retryable=False, provider_message_id=pmid)
