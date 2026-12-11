"""Turnstile: one form, one site, one use; anything else fails closed (ADR 0045, ADR 0095)."""

from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.identity.infrastructure.captcha import (
    CaptchaAction,
    CaptchaOff,
    Turnstile,
    TurnstileSite,
)
from gorbusha.features.identity.infrastructure.captcha_tokens import SpentCaptchaTokens

SECRET = SecretStr("turnstile-secret")
HOST = "gorbusha.tech"
ADDRESS = "203.0.113.7"
SIGN_IN = CaptchaAction.SIGN_IN
SUCCESS = {"success": True, "hostname": HOST, "action": SIGN_IN.value}


def turnstile(handler: Callable[[httpx.Request], httpx.Response], valkey: Redis) -> Turnstile:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return Turnstile(client, TurnstileSite(SECRET, HOST), SpentCaptchaTokens(valkey))


def token() -> str:
    """A token no other test has spent."""
    return f"token-{new_id()}"


async def test_only_this_forms_success_on_this_site_passes(valkey: Redis) -> None:
    sent: list[bytes] = []

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json=SUCCESS)

    assert await turnstile(answer, valkey).passed(token(), ADDRESS, SIGN_IN)
    assert b"secret=turnstile-secret" in sent[0]
    assert b"remoteip=203.0.113.7" in sent[0]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={"success": False, "error-codes": ["invalid-input-response"]}),
        httpx.Response(200, json={"success": False, "error-codes": ["timeout-or-duplicate"]}),
        httpx.Response(200, json={**SUCCESS, "success": "true"}),
        httpx.Response(200, json={**SUCCESS, "action": CaptchaAction.ADMIN_SIGN_IN.value}),
        httpx.Response(200, json={**SUCCESS, "hostname": "evil.example"}),
        httpx.Response(200, text="not json"),
        httpx.Response(500, json=SUCCESS),
    ],
)
async def test_anything_else_is_refused(valkey: Redis, response: httpx.Response) -> None:
    assert not await turnstile(lambda _request: response, valkey).passed(token(), ADDRESS, SIGN_IN)


async def test_a_token_opens_one_sign_in_and_is_never_asked_about_again(valkey: Redis) -> None:
    calls: list[bytes] = []

    def answer(request: httpx.Request) -> httpx.Response:
        calls.append(request.content)
        return httpx.Response(200, json=SUCCESS)

    captcha, once = turnstile(answer, valkey), token()

    assert await captcha.passed(once, ADDRESS, SIGN_IN)
    assert not await captcha.passed(once, ADDRESS, SIGN_IN)
    assert len(calls) == 1


async def test_a_missing_or_huge_token_is_refused_without_asking(valkey: Redis) -> None:
    def never(_request: httpx.Request) -> httpx.Response:
        raise AssertionError

    captcha = turnstile(never, valkey)

    assert not await captcha.passed(None, ADDRESS, SIGN_IN)
    assert not await captcha.passed("", ADDRESS, SIGN_IN)
    assert not await captcha.passed("x" * 4097, ADDRESS, SIGN_IN)


async def test_without_valkey_no_token_passes(unused_tcp_port: int) -> None:
    def never(_request: httpx.Request) -> httpx.Response:
        raise AssertionError

    unreachable = Redis(host="127.0.0.1", port=unused_tcp_port, socket_connect_timeout=0.1)
    try:
        assert not await turnstile(never, unreachable).passed(token(), ADDRESS, SIGN_IN)
    finally:
        await unreachable.aclose()


async def test_a_failed_connection_is_retried_once_a_timeout_never(valkey: Redis) -> None:
    calls: list[str] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append("connect")
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json=SUCCESS)

    def slow(request: httpx.Request) -> httpx.Response:
        calls.append("read")
        raise httpx.ReadTimeout("slow", request=request)

    recovered = await turnstile(flaky, valkey).passed(token(), ADDRESS, SIGN_IN)
    timed_out = await turnstile(slow, valkey).passed(token(), ADDRESS, SIGN_IN)

    assert recovered
    assert not timed_out
    assert calls == ["connect", "connect", "read"]


async def test_without_a_secret_the_check_is_off() -> None:
    assert await CaptchaOff().passed(None, ADDRESS, SIGN_IN)
