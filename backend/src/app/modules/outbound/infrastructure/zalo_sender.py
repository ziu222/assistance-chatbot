"""Adapter gửi tin văn bản qua Zalo OA Customer Service API v3.0 và OAuth v4 refresh (O5)."""

import logging
from dataclasses import dataclass

import httpx

from app.modules.outbound.domain.delivery import DeliveryOutcome, classify_http_status

log = logging.getLogger(__name__)

_SEND_TIMEOUT_SECONDS = 10.0

ZALO_ERR_TOKEN_INVALID = -216
ZALO_TOKEN_EXPIRED_ERROR = "zalo_token_expired"
# -201: tham số không hợp lệ; -213: khách chưa follow OA;
# -224: hết hạn mức gói OA; -230: khách chưa tương tác trong cửa sổ cho phép.
_NON_RETRYABLE_ZALO_ERRORS = frozenset({-201, -213, -224, -230})


@dataclass(frozen=True)
class ZaloTokenPair:
    access_token: str
    refresh_token: str | None = None


class ZaloOASender:
    """Gọi `POST {api_base_url}/v3.0/oa/message/cs`; không bao giờ log token hay nội dung tin."""

    def __init__(
        self,
        api_base_url: str,
        oauth_base_url: str = "https://oauth.zaloapp.com",
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_base_url = api_base_url.rstrip("/")
        self._oauth_base_url = oauth_base_url.rstrip("/")
        self._client = client

    async def send(self, *, recipient_id: str, text: str, access_token: str) -> DeliveryOutcome:
        url = f"{self._api_base_url}/v3.0/oa/message/cs"
        headers = {"access_token": access_token}
        payload = {
            "recipient": {"user_id": recipient_id},
            "message": {"text": text},
        }
        try:
            if self._client is not None:
                resp = await self._client.post(
                    url, headers=headers, json=payload, timeout=_SEND_TIMEOUT_SECONDS
                )
            else:
                async with httpx.AsyncClient(timeout=_SEND_TIMEOUT_SECONDS) as client:
                    resp = await client.post(url, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            return DeliveryOutcome(ok=False, retryable=True, error=type(exc).__name__)

        if not (200 <= resp.status_code < 300):
            return classify_http_status(resp.status_code, resp.text)

        try:
            body = resp.json()
        except ValueError:
            return DeliveryOutcome(ok=False, retryable=True, error="zalo_invalid_json")
        if not isinstance(body, dict):
            return DeliveryOutcome(ok=False, retryable=True, error="zalo_invalid_json")

        err_code = body.get("error")
        if err_code == 0:
            data = body.get("data")
            pmid = (
                str(data["message_id"])
                if isinstance(data, dict) and data.get("message_id") is not None
                else None
            )
            return DeliveryOutcome(ok=True, retryable=False, provider_message_id=pmid)

        if err_code == ZALO_ERR_TOKEN_INVALID:
            return DeliveryOutcome(ok=False, retryable=False, error=ZALO_TOKEN_EXPIRED_ERROR)

        if isinstance(err_code, int) and err_code in _NON_RETRYABLE_ZALO_ERRORS:
            return DeliveryOutcome(ok=False, retryable=False, error=f"zalo_error_{err_code}")

        code_label = str(err_code) if err_code is not None else "unknown"
        return DeliveryOutcome(ok=False, retryable=True, error=f"zalo_error_{code_label}")

    async def refresh_access_token(
        self, *, app_id: str, secret_key: str, refresh_token: str
    ) -> ZaloTokenPair | None:
        """Đổi `refresh_token` dùng 1 lần lấy cặp `(access_token, refresh_token)` mới."""
        if not app_id or not secret_key or not refresh_token:
            return None
        url = f"{self._oauth_base_url}/v4/oa/access_token"
        headers = {"secret_key": secret_key}
        form = {
            "refresh_token": refresh_token,
            "app_id": app_id,
            "grant_type": "refresh_token",
        }
        try:
            if self._client is not None:
                resp = await self._client.post(
                    url, headers=headers, data=form, timeout=_SEND_TIMEOUT_SECONDS
                )
            else:
                async with httpx.AsyncClient(timeout=_SEND_TIMEOUT_SECONDS) as client:
                    resp = await client.post(url, headers=headers, data=form)
        except httpx.HTTPError as exc:
            log.warning(
                "zalo token refresh network error", extra={"error_type": type(exc).__name__}
            )
            return None

        if not (200 <= resp.status_code < 300):
            log.warning("zalo token refresh http error", extra={"status": resp.status_code})
            return None
        try:
            data = resp.json()
        except ValueError:
            return None
        if not isinstance(data, dict):
            return None
        new_access = str(data.get("access_token") or "").strip()
        if not new_access:
            log.warning("zalo token refresh rejected", extra={"zalo_error": data.get("error")})
            return None
        raw_refresh = data.get("refresh_token")
        new_refresh = str(raw_refresh).strip() if raw_refresh else None
        return ZaloTokenPair(access_token=new_access, refresh_token=new_refresh)
