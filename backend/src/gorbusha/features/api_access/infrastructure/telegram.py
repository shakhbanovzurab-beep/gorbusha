"""The Telegram Bot API over HTTPS (G5.6)."""

from collections.abc import Sequence
from typing import Any, Protocol

import httpx

from gorbusha.features.shop_bot.contracts.bot import BotCommand

Keyboard = list[list[dict[str, Any]]]


class TelegramRefusedError(Exception):
    """Telegram answered `ok: false` or did not answer in time."""


class TelegramBot(Protocol):
    async def get_me(self, token: str) -> str: ...
    async def set_webhook(self, token: str, url: str, secret: str) -> None: ...
    async def delete_webhook(self, token: str) -> None: ...
    async def set_commands(self, token: str, commands: Sequence[BotCommand]) -> None: ...
    async def set_menu_button(self, token: str) -> None: ...
    async def send_message(
        self, token: str, chat_id: str, text: str, keyboard: Keyboard | None = None
    ) -> int | None: ...
    async def edit_message(
        self,
        token: str,
        chat_id: str,
        message_id: int,
        text: str,
        keyboard: Keyboard | None = None,
    ) -> None: ...
    async def delete_message(self, token: str, chat_id: str, message_id: int) -> None: ...
    async def answer_callback(
        self, token: str, callback_id: str, text: str | None = None
    ) -> None: ...
    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]: ...
    async def send_document(
        self, token: str, chat_id: str, filename: str, content: bytes, caption: str = ""
    ) -> None: ...
    async def download_file(self, token: str, file_id: str) -> bytes: ...


FILE_TIMEOUT = 60.0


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

    async def set_commands(self, token: str, commands: Sequence[BotCommand]) -> None:
        await self._call(
            token,
            "setMyCommands",
            {
                "commands": [
                    {"command": item.command, "description": item.description} for item in commands
                ]
            },
        )

    async def set_menu_button(self, token: str) -> None:
        await self._call(token, "setChatMenuButton", {"menu_button": {"type": "commands"}})

    async def send_message(
        self, token: str, chat_id: str, text: str, keyboard: Keyboard | None = None
    ) -> int | None:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text[:4096],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if keyboard:
            body["reply_markup"] = {"inline_keyboard": keyboard}
        result = await self._call(token, "sendMessage", body)
        return result.get("message_id") if isinstance(result, dict) else None

    async def edit_message(
        self,
        token: str,
        chat_id: str,
        message_id: int,
        text: str,
        keyboard: Keyboard | None = None,
    ) -> None:
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text[:4096],
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if keyboard:
            body["reply_markup"] = {"inline_keyboard": keyboard}
        else:
            body["reply_markup"] = {"inline_keyboard": []}
        await self._call(token, "editMessageText", body)

    async def delete_message(self, token: str, chat_id: str, message_id: int) -> None:
        await self._call(token, "deleteMessage", {"chat_id": chat_id, "message_id": message_id})

    async def answer_callback(self, token: str, callback_id: str, text: str | None = None) -> None:
        body: dict[str, Any] = {"callback_query_id": callback_id}
        if text:
            body["text"] = text[:200]
        await self._call(token, "answerCallbackQuery", body)

    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        result = await self._call(
            token, "getUpdates", {"offset": offset, "timeout": 0, "limit": 50}
        )
        return result if isinstance(result, list) else []

    async def send_document(
        self, token: str, chat_id: str, filename: str, content: bytes, caption: str = ""
    ) -> None:
        data: dict[str, str] = {"chat_id": chat_id}
        if caption:
            data["caption"] = caption[:1024]
            data["parse_mode"] = "HTML"
        files = {
            "document": (
                filename,
                content,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        }
        try:
            response = await self._client.post(
                f"{self._base}/bot{token}/sendDocument",
                data=data,
                files=files,
                timeout=FILE_TIMEOUT,
            )
            answer = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise TelegramRefusedError from error
        if not response.is_success or not isinstance(answer, dict) or not answer.get("ok"):
            raise TelegramRefusedError

    async def download_file(self, token: str, file_id: str) -> bytes:
        result = await self._call(token, "getFile", {"file_id": file_id})
        path = result.get("file_path") if isinstance(result, dict) else None
        if not isinstance(path, str) or not path:
            raise TelegramRefusedError
        try:
            response = await self._client.get(
                f"{self._base}/file/bot{token}/{path}", timeout=FILE_TIMEOUT
            )
        except httpx.HTTPError as error:
            raise TelegramRefusedError from error
        if not response.is_success:
            raise TelegramRefusedError
        return response.content

    async def _call(self, token: str, method: str, body: dict[str, Any]) -> object:
        try:
            response = await self._client.post(f"{self._base}/bot{token}/{method}", json=body)
            answer = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise TelegramRefusedError from error
        if not response.is_success or not isinstance(answer, dict) or not answer.get("ok"):
            raise TelegramRefusedError
        return answer.get("result")
