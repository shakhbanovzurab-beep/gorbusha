"""Cloudflare Turnstile, the only captcha (ADR 0045 point 4).

Every sign-in, a person's and the admin's, carries a token (ADR 0095). The server claims the
token once (`captcha_tokens.py`), then asks `siteverify` and lets the form through only on
`success: true` for the widget's own action and, when known, the site's own hostname; any
other answer, a timeout or a network failure refuses it (fail closed). A token is single-use
and Cloudflare may already have spent it when a read times out, so only a failed connection
is retried, once. The request leaves over IPv4: the draft's host had no IPv6 route while
Cloudflare publishes AAAA records, and every call hung until the timeout. Without a secret
(development only; the gate requires it elsewhere) the check is off.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Protocol

import httpx
import structlog
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.features.identity.infrastructure.captcha_tokens import SpentCaptchaTokens

SITEVERIFY_URL: Final = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT: Final = httpx.Timeout(5.0, connect=2.0)
MAX_TOKEN_LENGTH: Final = 4096
log = structlog.stdlib.get_logger(__name__)


class CaptchaAction(StrEnum):
    """The form a widget stands on; the cabinet renders it with the same `action`."""

    SIGN_IN = "sign_in"
    ADMIN_SIGN_IN = "admin_sign_in"


class Captcha(Protocol):
    """Whether a form's captcha token proves a person."""

    async def passed(self, token: str | None, remote_address: str, action: CaptchaAction) -> bool:
        """True only when the provider confirmed the token for this form, once."""
        ...


class CaptchaOff:
    """No captcha: development without a Turnstile secret."""

    async def passed(self, token: str | None, remote_address: str, action: CaptchaAction) -> bool:
        """Every form passes."""
        del token, remote_address, action
        return True


@dataclass(frozen=True, slots=True)
class TurnstileSite:
    """The site's secret and, when known, the hostname its widgets must stand on."""

    secret: SecretStr
    hostname: str | None


class Turnstile:
    """Server-side verification of Turnstile tokens."""

    def __init__(
        self, client: httpx.AsyncClient, site: TurnstileSite, spent: SpentCaptchaTokens
    ) -> None:
        self._client = client
        self._site = site
        self._spent = spent

    async def passed(self, token: str | None, remote_address: str, action: CaptchaAction) -> bool:
        """Claim the token once, ask Cloudflare; refuse on anything but this form's success."""
        if not token or len(token) > MAX_TOKEN_LENGTH:
            return False
        if not await self._spent.claim(token):
            return False
        form = {
            "secret": self._site.secret.get_secret_value(),
            "response": token,
            "remoteip": remote_address,
        }
        for attempt in (1, 2):
            try:
                response = await self._client.post(SITEVERIFY_URL, data=form)
            except httpx.ConnectError:
                if attempt == 1:
                    continue
                log.warning("Turnstile недоступен, капча не пройдена")
                return False
            except httpx.HTTPError as error:
                log.warning("Проверка Turnstile не завершилась", error=type(error).__name__)
                return False
            return _succeeded(response, action, self._site.hostname)
        return False


@asynccontextmanager
async def open_captcha(
    secret: SecretStr | None, hostname: str | None, valkey: Redis
) -> AsyncIterator[Captcha]:
    """Turnstile with its own HTTP client over IPv4, or no captcha without a secret."""
    if secret is None:
        log.info("Капча выключена: секрет Turnstile не задан")
        yield CaptchaOff()
        return
    # S104/B104 — ложное срабатывание: это адрес-источник исходящего соединения (любой IPv4),
    # а не прослушивание всех интерфейсов.
    transport = httpx.AsyncHTTPTransport(local_address="0.0.0.0", retries=0)  # noqa: S104  # nosec B104
    async with httpx.AsyncClient(transport=transport, timeout=TIMEOUT) as client:
        yield Turnstile(client, TurnstileSite(secret, hostname), SpentCaptchaTokens(valkey))


def _succeeded(response: httpx.Response, action: CaptchaAction, hostname: str | None) -> bool:
    if response.status_code != httpx.codes.OK:
        log.warning("Turnstile ответил ошибкой", status=response.status_code)
        return False
    try:
        payload = response.json()
    except ValueError:
        log.warning("Ответ Turnstile не JSON")
        return False
    if not isinstance(payload, dict) or payload.get("success") is not True:
        codes = payload.get("error-codes") if isinstance(payload, dict) else None
        log.info("Капча не пройдена", error_codes=codes, action=action.value)
        return False
    if payload.get("action") != action.value:
        log.warning("Токен капчи выдан другой форме", action=action.value)
        return False
    if hostname is not None and payload.get("hostname") != hostname:
        log.warning("Токен капчи выдан другому сайту", action=action.value)
        return False
    return True
