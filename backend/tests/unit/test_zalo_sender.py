"""Kiểm thử `ZaloOASender` dùng `httpx.MockTransport` (không gọi mạng thật)."""

import json

import httpx
import pytest

from app.modules.outbound.infrastructure.zalo_sender import (
    ZALO_TOKEN_EXPIRED_ERROR,
    ZaloOASender,
)


@pytest.mark.asyncio
async def test_zalo_sender_success_extracts_message_id():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["token"] = request.headers.get("access_token")
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"error": 0, "message": "Success", "data": {"message_id": "z_pmid_123"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", client=client)
        outcome = await sender.send(
            recipient_id="zalo_u1", text="Xin chào bạn!", access_token="tok_abc"
        )

    assert outcome.ok is True
    assert outcome.retryable is False
    assert outcome.provider_message_id == "z_pmid_123"
    assert captured["url"] == "https://openapi.zalo.me/v3.0/oa/message/cs"
    assert captured["token"] == "tok_abc"
    assert captured["body"] == {
        "recipient": {"user_id": "zalo_u1"},
        "message": {"text": "Xin chào bạn!"},
    }


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("zalo_error", "expected_error", "retryable"),
    [
        (-216, ZALO_TOKEN_EXPIRED_ERROR, False),
        (-213, "zalo_error_-213", False),
        (-230, "zalo_error_-230", False),
        (-224, "zalo_error_-224", False),
        (-500, "zalo_error_-500", True),
    ],
)
async def test_zalo_sender_classifies_zalo_error_codes(zalo_error, expected_error, retryable):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": zalo_error, "message": "err"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", client=client)
        outcome = await sender.send(recipient_id="u1", text="hi", access_token="tok")

    assert outcome.ok is False
    assert outcome.retryable is retryable
    assert outcome.error == expected_error


@pytest.mark.asyncio
async def test_zalo_sender_http_and_network_errors():
    def http_503(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="upstream down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(http_503)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", client=client)
        outcome = await sender.send(recipient_id="u1", text="hi", access_token="tok")
    assert outcome.ok is False and outcome.retryable is True

    def net_err(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(net_err)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", client=client)
        outcome = await sender.send(recipient_id="u1", text="hi", access_token="tok")
    assert outcome.ok is False and outcome.retryable is True and outcome.error == "ConnectTimeout"


@pytest.mark.asyncio
async def test_zalo_sender_refresh_access_token_success_and_failure():
    captured: dict = {}

    def ok_handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["secret_key"] = request.headers.get("secret_key")
        captured["body"] = request.content.decode("utf-8")
        return httpx.Response(
            200,
            json={"access_token": "new_at_1", "refresh_token": "new_rt_1", "expires_in": 90000},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", "https://oauth.zaloapp.com", client=client)
        pair = await sender.refresh_access_token(
            app_id="app_123", secret_key="sec_456", refresh_token="old_rt_1"
        )

    assert pair is not None
    assert pair.access_token == "new_at_1"
    assert pair.refresh_token == "new_rt_1"
    assert captured["url"] == "https://oauth.zaloapp.com/v4/oa/access_token"
    assert captured["secret_key"] == "sec_456"
    assert "grant_type=refresh_token" in captured["body"]
    assert "refresh_token=old_rt_1" in captured["body"]

    def fail_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": -14014, "error_name": "Invalid refresh token"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail_handler)) as client:
        sender = ZaloOASender("https://openapi.zalo.me", "https://oauth.zaloapp.com", client=client)
        assert (
            await sender.refresh_access_token(
                app_id="app_123", secret_key="sec_456", refresh_token="bad_rt"
            )
            is None
        )
