"""The Telegram Bot API over HTTPS (G5.6)."""

from typing import Any, Protocol

import httpx


class TelegramRefusedError(Exception):
    """Telegram answered `ok: false` or did not answer in time."""


class TelegramBot(Protocol):
    async def get_me(self, token: str) -> str: ...
    async def set_webhook(self, token: str, url: str, secret: str) -> None: ...
    async def delete_webhook(self, token: str) -> None: ...
    async def send_message(self, token: str, chat_id: str, text: str) -> None: ...
    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]: ...


class TelegramHttp:
    """Calls `api.telegram.org/bot<token>/…`; the token never reaches a log line."""

    def __init__(
        self, client: httpx.AsyncClient, base_url: str = "https://api.telegram.org"
    ) -> None:
        self._client = client
        self._base = base_url.rstrip("/")

    async def get_me(self, token: str) -> str:
        result = await self._call(token, "getMe", {})
        username = result.get("username") if isinstance(result, dict) else None
        if not isinstance(username, str) or not username:
            raise TelegramRefusedError
        return username

    async def set_webhook(self, token: str, url: str, secret: str) -> None:
        await self._call(token, "setWebhook", {"url": url, "secret_token": secret})

    async def delete_webhook(self, token: str) -> None:
        await self._call(token, "deleteWebhook", {"drop_pending_updates": False})

    async def send_message(self, token: str, chat_id: str, text: str) -> None:
        await self._call(token, "sendMessage", {"chat_id": chat_id, "text": text[:4096]})

    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        result = await self._call(
            token, "getUpdates", {"offset": offset, "timeout": 0, "limit": 50}
        )
        return result if isinstance(result, list) else []

    async def _call(self, token: str, method: str, body: dict[str, Any]) -> object:
        try:
            response = await self._client.post(f"{self._base}/bot{token}/{method}", json=body)
            answer = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise TelegramRefusedError from error
        if not response.is_success or not isinstance(answer, dict) or not answer.get("ok"):
            raise TelegramRefusedError
        return answer.get("result")
