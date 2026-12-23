"""Connecting a bot and running its webhook or polling loop (G5.6)."""

import hmac
import secrets
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.telegram_dispatch import UpdateDispatch
from gorbusha.features.api_access.application.telegram_menu import set_menu
from gorbusha.features.api_access.application.telegram_polling import BotPolling
from gorbusha.features.api_access.application.telegram_sender import TelegramParts, TelegramSender
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord
from gorbusha.features.api_access.infrastructure.telegram import TelegramRefusedError


@dataclass(frozen=True, slots=True)
class TelegramDraft:
    bot_token: str
    chat_id: str
    events: list[WebhookEvent]
    mode: TelegramMode


@dataclass(frozen=True, slots=True)
class TelegramFacts:
    status: str
    bot_username: str | None
    bot_token_prefix: str | None
    webhook_url: str
    webhook_secret_prefix: str | None
    chat_id: str | None
    events: tuple[str, ...]
    last_update_at: datetime | None
    mode: str


class Telegram:
    """One bot per account, encrypted at rest and paused without disconnecting."""

    def __init__(
        self,
        parts: TelegramParts,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = parts.transactions
        self._bot = parts.bot
        self._secrets = parts.secrets
        self._base = parts.public_base.rstrip("/")
        self._ports = parts.ports
        self._clock = clock
        self.sender = TelegramSender(parts)
        self._dispatch = UpdateDispatch(parts, self.sender)
        self._polling = BotPolling(parts, self.sender, self._dispatch)

    async def get(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id), read_only=True
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
        return _facts(row, access.account_id, self._base)

    async def connect(self, access: ApiAccess, draft: TelegramDraft) -> TelegramFacts:
        token = draft.bot_token.strip()
        if not 1 <= len(token) <= 200 or ":" not in token:
            raise AppError("telegram_token_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if not draft.chat_id.strip() or len(draft.chat_id) > 64:
            raise AppError("telegram_chat_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if not draft.events:
            raise AppError("telegram_events_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        try:
            username = await self._bot.get_me(token)
        except TelegramRefusedError as error:
            raise AppError("telegram_token_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        secret = secrets.token_urlsafe(32)
        url = f"{self._base}/v1/telegram/webhook/{access.account_id}"
        try:
            if draft.mode is TelegramMode.WEBHOOK:
                await self._bot.set_webhook(token, url, secret)
            else:
                await self._bot.delete_webhook(token)
            await set_menu(self._bot, token, self._ports, access.account_id, access.kind)
        except TelegramRefusedError as error:
            raise AppError("telegram_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from error
        now = self._clock()
        cipher = self._secrets.encrypt(token)
        secret_cipher = self._secrets.encrypt(secret)
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is None:
                row = TelegramConnectionRecord(account_id=access.account_id)
                session.add(row)
            row.status = "active"
            row.bot_username = username
            row.token_ciphertext = cipher
            row.token_prefix = f"{token[:4]}…"
            row.webhook_secret_ciphertext = secret_cipher
            row.webhook_secret_prefix = f"{secret[:8]}…"
            row.chat_id = draft.chat_id.strip()
            row.events = [event.value for event in draft.events]
            row.mode = draft.mode.value
            # Номера обновлений у каждого бота свои: чужой номер отрезал бы новые сообщения.
            row.last_update_id = 0
            row.last_update_at = None
            row.created_by = access.user_id
            row.updated_at = now
        self.sender.menu_set(access.account_id)
        return await self.get(access)

    async def pause(self, access: ApiAccess, *, paused: bool) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is None or row.status == "disconnected":
                raise AppError("telegram_not_connected", HTTPStatus.CONFLICT)
            row.status = "paused" if paused else "active"
            row.updated_at = self._clock()
        return await self.get(access)

    async def disconnect(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id), read_only=True
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            cipher = None if row is None else row.token_ciphertext
        token = self._secrets.decrypt(cipher) if cipher is not None else None
        if token is not None:
            with suppress(TelegramRefusedError):
                await self._bot.delete_webhook(token)
        async with self._transactions.begin(
            TenancyScope(access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is not None:
                row.status = "disconnected"
                row.bot_username = None
                row.token_ciphertext = None
                row.token_prefix = None
                row.webhook_secret_ciphertext = None
                row.webhook_secret_prefix = None
                row.chat_id = None
                row.events = []
                row.updated_at = self._clock()
        return await self.get(access)

    async def handle_webhook(
        self, account_id: UUID, provided_secret: str | None, update: dict[str, Any]
    ) -> None:
        row = await self.sender.connection(account_id)
        if row is None:
            # Тот же ответ, что на неверный секрет: наличие подключения нельзя выведать.
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        stored = row["webhook_secret_ciphertext"]
        if stored is None or provided_secret is None:
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if not hmac.compare_digest(self._secrets.decrypt(stored), provided_secret):
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if row["status"] != "active":
            return
        await self._dispatch.apply(row, update)

    async def poll(self) -> int:
        """Ask Telegram for the updates of every bot connected without a webhook."""
        return await self._polling.round()


def _facts(row: TelegramConnectionRecord | None, account_id: UUID, base: str) -> TelegramFacts:
    return TelegramFacts(
        status="disconnected" if row is None else row.status,
        bot_username=None if row is None else row.bot_username,
        bot_token_prefix=None if row is None else row.token_prefix,
        webhook_url=f"{base}/v1/telegram/webhook/{account_id}",
        webhook_secret_prefix=None if row is None else row.webhook_secret_prefix,
        chat_id=None if row is None else row.chat_id,
        events=() if row is None else tuple(row.events),
        last_update_at=None if row is None else row.last_update_at,
        mode="webhook" if row is None else row.mode,
    )
