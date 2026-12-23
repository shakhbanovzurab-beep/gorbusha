"""What the account's bot sends: messages, files, notices and its native menu (G5.6)."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import text as sql

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram_commands import TelegramCommands
from gorbusha.features.api_access.application.telegram_inbox import TelegramInbox
from gorbusha.features.api_access.application.telegram_menu import ensure_menu, set_menu
from gorbusha.features.api_access.application.telegram_updates import keyboard as buttons
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.telegram import TelegramBot, TelegramRefusedError
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard, BotTarget
from gorbusha.features.workspaces.contracts import (
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    PublicAccount,
)

LOOKUP = sql(
    "SELECT account_id, status, bot_username, token_ciphertext, "
    "webhook_secret_ciphertext, chat_id, events, mode, created_by, last_update_id "
    "FROM api_access_telegram_by_account(:account_id)"
)
# Задачи удаления подсказок держим до конца, иначе сборщик может отменить их на полпути.
_NOTIFICATIONS: set[asyncio.Task[None]] = set()
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TelegramParts:
    """What the Telegram service reads and calls."""

    transactions: Transactions
    bot: TelegramBot
    secrets: SecretBox
    commands: TelegramCommands
    public_base: str
    ports: PortDirectory
    inbox: TelegramInbox


class TelegramSender:
    """Sends through the bot an account connected; a refused call never raises."""

    def __init__(self, parts: TelegramParts) -> None:
        self._transactions = parts.transactions
        self._bot = parts.bot
        self._secrets = parts.secrets
        self._ports = parts.ports
        self._menu_synced: set[UUID] = set()

    async def connection(self, account_id: UUID) -> dict[str, Any] | None:
        """The account's connection row, read before its tenancy is known."""
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            row = (
                (await session.execute(LOOKUP, {"account_id": account_id})).mappings().one_or_none()
            )
        return None if row is None else dict(row)

    def token_of(self, row: dict[str, Any]) -> str | None:
        """The bot's token of a connection row; None once the bot is disconnected."""
        cipher = row.get("token_ciphertext")
        return None if cipher is None else self._secrets.decrypt(cipher)

    async def kind_of(self, account_id: UUID) -> AccountKind | None:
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

    async def send(self, target: BotTarget, text: str, keyboard: BotKeyboard = ()) -> int | None:
        """Send one message and return its Telegram message id."""
        token = await self._token(target.account_id)
        if token is None:
            return None
        with suppress(TelegramRefusedError):
            return await self._bot.send_message(token, str(target.chat_id), text, buttons(keyboard))
        return None

    async def notify(self, target: BotTarget, text: str) -> None:
        """Send a short status notice that disappears on its own."""
        token = await self._token(target.account_id)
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
        self, target: BotTarget, message_id: int, text: str, keyboard: BotKeyboard = ()
    ) -> None:
        """Replace the text and keyboard of one message."""
        token = await self._token(target.account_id)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.edit_message(
                token, str(target.chat_id), message_id, text, buttons(keyboard)
            )

    async def delete(self, target: BotTarget, message_id: int) -> None:
        """Delete one bot message; a refused deletion stays silent."""
        token = await self._token(target.account_id)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.delete_message(token, str(target.chat_id), message_id)

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        """Answer a button callback so the client stops its spinner."""
        token = await self._token(target.account_id)
        if token is None:
            return
        with suppress(TelegramRefusedError):
            await self._bot.answer_callback(token, callback_id, text)

    async def send_document(
        self, target: BotTarget, filename: str, content: bytes, caption: str = ""
    ) -> bool:
        """Send a file to the chat; False when the bot cannot deliver it."""
        token = await self._token(target.account_id)
        if token is None:
            return False
        try:
            await self._bot.send_document(token, str(target.chat_id), filename, content, caption)
        except TelegramRefusedError:
            return False
        return True

    async def download_document(self, account_id: UUID, file_id: str) -> bytes | None:
        """Download a document received by the account's bot, or None on failure."""
        token = await self._token(account_id)
        if token is None:
            return None
        try:
            return await self._bot.download_file(token, file_id)
        except TelegramRefusedError:
            return None

    async def sync_menu(self, account_id: UUID) -> None:
        """Update the connected bot's native command menu for its current mode."""
        row = await self.connection(account_id)
        if row is None or row["status"] == "disconnected":
            return
        token = self.token_of(row)
        if token is None:
            return
        kind = await self.kind_of(account_id)
        if kind is None:
            return
        try:
            await set_menu(self._bot, token, self._ports, account_id, kind)
        except TelegramRefusedError:
            log.warning("Не удалось обновить меню Telegram-бота", account_id=str(account_id))
            return
        self.menu_set(account_id)

    async def sync_menu_once(self, account_id: UUID, token: str) -> None:
        """Set the bot's native menu the first time this process meets the bot."""
        if account_id in self._menu_synced:
            return
        kind = await self.kind_of(account_id)
        if kind is not None and await ensure_menu(self._bot, token, self._ports, account_id, kind):
            self.menu_set(account_id)

    def menu_set(self, account_id: UUID) -> None:
        """Remember that the bot's menu is current in this process."""
        self._menu_synced.add(account_id)

    async def _token(self, account_id: UUID) -> str | None:
        row = await self.connection(account_id)
        return None if row is None else self.token_of(row)
