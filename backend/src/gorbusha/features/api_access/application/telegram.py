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

from sqlalchemy import select, text

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram_commands import (
    CommandRequest,
    TelegramCommands,
)
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import (
    TelegramMode,
    WebhookEvent,
)
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.telegram import (
    TelegramBot,
    TelegramRefusedError,
)
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
)

LOOKUP = text(
    "SELECT account_id, status, bot_username, token_ciphertext, "
    "webhook_secret_ciphertext, chat_id, events, mode, created_by, last_update_id "
    "FROM api_access_telegram_by_account(:account_id)"
)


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


@dataclass(frozen=True, slots=True)
class _Found:
    home: Home
    row: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TelegramParts:
    """What the Telegram service reads and calls."""

    transactions: HomeTransactions
    bot: TelegramBot
    secrets: SecretBox
    commands: TelegramCommands
    public_base: str
    ports: PortDirectory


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
        self._commands = parts.commands
        self._base = parts.public_base.rstrip("/")
        self._ports = parts.ports
        self._clock = clock

    async def get(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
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
        except TelegramRefusedError as error:
            raise AppError("telegram_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from error
        now = self._clock()
        cipher = self._secrets.encrypt(token)
        secret_cipher = self._secrets.encrypt(secret)
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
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
            row.created_by = access.user_id
            row.updated_at = now
        return await self.get(access)

    async def pause(self, access: ApiAccess, *, paused: bool) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            if row is None or row.status == "disconnected":
                raise AppError("telegram_not_connected", HTTPStatus.CONFLICT)
            row.status = "paused" if paused else "active"
            row.updated_at = self._clock()
        return await self.get(access)

    async def disconnect(self, access: ApiAccess) -> TelegramFacts:
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id), read_only=True
        ) as session:
            row = await session.get(TelegramConnectionRecord, access.account_id)
            token = self._token(row)
        if token is not None:
            with suppress(TelegramRefusedError):
                await self._bot.delete_webhook(token)
        async with self._transactions.begin(
            TenancyScope(access.home, access.user_id, access.account_id)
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
        found = await self._find(account_id)
        if found is None:
            return
        row = found.row
        stored = row["webhook_secret_ciphertext"]
        if stored is None or provided_secret is None:
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if not hmac.compare_digest(self._secrets.decrypt(stored), provided_secret):
            raise AppError("telegram_secret_invalid", HTTPStatus.UNAUTHORIZED)
        if row["status"] != "active":
            return
        await self._update(found.home, row, update)

    async def poll(self, home: Home) -> int:
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, sweep=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(TelegramConnectionRecord).where(
                        TelegramConnectionRecord.status == "active",
                        TelegramConnectionRecord.mode == "polling",
                    )
                )
            )
        seen = 0
        for row in rows:
            token = self._token(row)
            if token is None:
                continue
            try:
                updates = await self._bot.get_updates(token, int(row.last_update_id) + 1)
            except TelegramRefusedError:
                continue
            for update in updates:
                await self._update(home, _row_dict(row), update)
                seen += 1
        return seen

    async def _update(self, home: Home, row: dict[str, Any], update: dict[str, Any]) -> None:
        update_id = update.get("update_id")
        message = update.get("message")
        if not isinstance(update_id, int) or not isinstance(message, dict):
            return
        if update_id <= int(row["last_update_id"]):
            return
        chat = message.get("chat")
        chat_id = str(chat.get("id")) if isinstance(chat, dict) else None
        if chat_id is None or chat_id != row["chat_id"]:
            return
        text_value = message.get("text")
        if not isinstance(text_value, str):
            return
        org_id = row["account_id"]
        user_id = row["created_by"]
        token = self._token_from_dict(row)
        if token is None or user_id is None:
            return
        kind = await self._kind(home, org_id)
        if kind is None:
            return
        reply = await self._commands.execute(
            CommandRequest(
                home,
                org_id,
                user_id,
                text_value,
                update_id,
                row["bot_username"] or "telegram_bot",
                kind,
            )
        )
        with suppress(TelegramRefusedError):
            await self._bot.send_message(token, chat_id, reply)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            record = await session.get(TelegramConnectionRecord, org_id)
            if record is not None:
                record.last_update_id = update_id
                record.last_update_at = self._clock()

    async def _kind(self, home: Home, account_id: UUID) -> AccountKind | None:
        """The account kind a command may act for; a frozen account gets none."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            account: PublicAccount | None = await self._ports.get(
                PUBLIC_ACCOUNT_READER
            ).public_account(session, account_id)
        if account is None or account.status is not AccountStatus.ACTIVE:
            return None
        return account.kind

    async def _find(self, account_id: UUID) -> _Found | None:
        for home in Home:
            async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
                row = (
                    (await session.execute(LOOKUP, {"account_id": account_id}))
                    .mappings()
                    .one_or_none()
                )
            if row is not None:
                return _Found(home, dict(row))
        return None

    def _token(self, row: TelegramConnectionRecord | None) -> str | None:
        if row is None or row.token_ciphertext is None:
            return None
        return self._secrets.decrypt(row.token_ciphertext)

    def _token_from_dict(self, row: dict[str, Any]) -> str | None:
        cipher = row.get("token_ciphertext")
        return None if cipher is None else self._secrets.decrypt(cipher)


def _row_dict(row: TelegramConnectionRecord) -> dict[str, Any]:
    return {
        "account_id": row.account_id,
        "status": row.status,
        "bot_username": row.bot_username,
        "token_ciphertext": row.token_ciphertext,
        "webhook_secret_ciphertext": row.webhook_secret_ciphertext,
        "chat_id": row.chat_id,
        "events": row.events,
        "mode": row.mode,
        "created_by": row.created_by,
        "last_update_id": row.last_update_id,
    }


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
