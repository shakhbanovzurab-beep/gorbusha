"""Connecting a bot and running its webhook or polling loop (G5.6)."""

import asyncio
import hmac
import secrets
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select, text

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram_commands import (
    CommandRequest,
    TelegramCommands,
)
from gorbusha.features.api_access.application.telegram_menu import ensure_menu, set_menu
from gorbusha.features.api_access.application.telegram_updates import (
    bot_update as _bot_update,
)
from gorbusha.features.api_access.application.telegram_updates import keyboard as _keyboard
from gorbusha.features.api_access.channels.http.access import ApiAccess
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.telegram import TelegramBot, TelegramRefusedError
from gorbusha.features.shop_bot.contracts.bot import (
    SHOP_BOT,
    BotKeyboard,
    BotTarget,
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
# Задачи удаления подсказок держим до конца, иначе сборщик может отменить их на полпути.
_NOTIFICATIONS: set[asyncio.Task[None]] = set()
log = structlog.stdlib.get_logger(__name__)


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
    row: dict[str, Any]


@dataclass(frozen=True, slots=True)
class TelegramParts:
    """What the Telegram service reads and calls."""

    transactions: Transactions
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
        self._menu_synced: set[UUID] = set()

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
            row.created_by = access.user_id
            row.updated_at = now
        self._menu_synced.add(access.account_id)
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
        await self._update(row, update)

    async def poll(self) -> int:
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = list(
                await session.scalars(
                    select(TelegramConnectionRecord).where(
                        TelegramConnectionRecord.status == "active"
                    )
                )
            )
        seen = 0
        for row in rows:
            cipher = row.token_ciphertext
            token = None if cipher is None else self._secrets.decrypt(cipher)
            if token is None:
                continue
            if row.account_id not in self._menu_synced:
                kind = await self._kind(row.account_id)
                if kind is not None and await ensure_menu(
                    self._bot, token, self._ports, row.account_id, kind
                ):
                    self._menu_synced.add(row.account_id)
            if row.mode != "polling":
                continue
            try:
                updates = await self._bot.get_updates(token, int(row.last_update_id) + 1)
            except TelegramRefusedError:
                continue
            for update in updates:
                await self._update(_row_dict(row), update)
                seen += 1
        return seen

    async def _update(self, row: dict[str, Any], update: dict[str, Any]) -> None:
        update_id = update.get("update_id")
        if not isinstance(update_id, int) or update_id <= int(row["last_update_id"]):
            return
        parsed = _bot_update(update, row.get("bot_username"))
        if parsed is None:
            return
        org_id = row["account_id"]
        user_id = row["created_by"]
        token = _token_from_dict(row, self._secrets)
        if token is None:
            return
        if org_id not in self._menu_synced:
            kind = await self._kind(org_id)
            if kind is not None and await ensure_menu(self._bot, token, self._ports, org_id, kind):
                self._menu_synced.add(org_id)
        for shop in self._ports.all(SHOP_BOT):
            if await shop.handle(org_id, parsed, self):
                await self._remember(org_id, update_id)
                return
        if user_id is None or str(parsed.chat_id) != row["chat_id"] or parsed.text is None:
            await self._remember(org_id, update_id)
            return
        kind = await self._kind(org_id)
        if kind is None:
            await self._remember(org_id, update_id)
            return
        reply = await self._commands.execute(
            CommandRequest(
                org_id,
                user_id,
                parsed.text,
                update_id,
                row["bot_username"] or "telegram_bot",
                kind,
            )
        )
        with suppress(TelegramRefusedError):
            await self._bot.send_message(token, str(parsed.chat_id), reply)
        await self._remember(org_id, update_id)

    async def send(
        self,
        target: BotTarget,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> int | None:
        found = await self._find(target.account_id)
        if found is None:
            return None
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return None
        with suppress(TelegramRefusedError):
            return await self._bot.send_message(
                token, str(target.chat_id), text, _keyboard(keyboard)
            )
        return None

    async def notify(self, target: BotTarget, text: str) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return
        chat_id = str(target.chat_id)
        try:
            message_id = await self._bot.send_message(token, chat_id, text)
        except TelegramRefusedError:
            return
        if message_id is None:
            return
        task = asyncio.create_task(self._remove_notice(token, chat_id, message_id, seconds=1))
        _NOTIFICATIONS.add(task)
        task.add_done_callback(_NOTIFICATIONS.discard)

    async def _remove_notice(
        self, token: str, chat_id: str, message_id: int, *, seconds: float
    ) -> None:
        await asyncio.sleep(seconds)
        with suppress(TelegramRefusedError):
            await self._bot.delete_message(token, chat_id, message_id)

    async def edit(
        self,
        target: BotTarget,
        message_id: int,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.edit_message(
                token, str(target.chat_id), message_id, text, _keyboard(keyboard)
            )

    async def delete(self, target: BotTarget, message_id: int) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.delete_message(token, str(target.chat_id), message_id)

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        found = await self._find(target.account_id)
        if found is None:
            return
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.answer_callback(token, callback_id, text)

    async def sync_menu(self, account_id: UUID) -> None:
        found = await self._find(account_id)
        if found is None or found.row["status"] == "disconnected":
            return
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return
        kind = await self._kind(account_id)
        if kind is None:
            return
        try:
            await set_menu(self._bot, token, self._ports, account_id, kind)
        except TelegramRefusedError:
            log.warning("Не удалось обновить меню Telegram-бота", account_id=str(account_id))
            return
        self._menu_synced.add(account_id)

    async def send_document(
        self, target: BotTarget, filename: str, content: bytes, caption: str = ""
    ) -> bool:
        found = await self._find(target.account_id)
        if found is None:
            return False
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return False
        try:
            await self._bot.send_document(token, str(target.chat_id), filename, content, caption)
        except TelegramRefusedError:
            return False
        return True

    async def download_document(self, account_id: UUID, file_id: str) -> bytes | None:
        found = await self._find(account_id)
        if found is None:
            return None
        token = _token_from_dict(found.row, self._secrets)
        if token is None:
            return None
        try:
            return await self._bot.download_file(token, file_id)
        except TelegramRefusedError:
            return None

    async def _remember(self, org_id: UUID, update_id: int) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            record = await session.get(TelegramConnectionRecord, org_id)
            if record is not None:
                record.last_update_id = update_id
                record.last_update_at = self._clock()

    async def _kind(self, account_id: UUID) -> AccountKind | None:
        """The account kind a command may act for; a frozen account gets none."""
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            account: PublicAccount | None = await self._ports.get(
                PUBLIC_ACCOUNT_READER
            ).public_account(session, account_id)
        if account is None or account.status is not AccountStatus.ACTIVE:
            return None
        return account.kind

    async def _find(self, account_id: UUID) -> _Found | None:
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            row = (
                (await session.execute(LOOKUP, {"account_id": account_id})).mappings().one_or_none()
            )
        if row is not None:
            return _Found(dict(row))
        return None


def _token_from_dict(row: dict[str, Any], secrets: SecretBox) -> str | None:
    cipher = row.get("token_ciphertext")
    return None if cipher is None else secrets.decrypt(cipher)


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
