"""Applying one Telegram update: the shop bot first, then the staff cabinet commands."""

from contextlib import suppress
from typing import Any
from uuid import UUID

from gorbusha.features.api_access.application.telegram_access import staff_allowed
from gorbusha.features.api_access.application.telegram_commands import CommandRequest
from gorbusha.features.api_access.application.telegram_inbox import (
    IncomingUpdate,
    bot_id_of,
    update_id_of,
)
from gorbusha.features.api_access.application.telegram_sender import TelegramParts, TelegramSender
from gorbusha.features.api_access.application.telegram_updates import bot_update
from gorbusha.features.api_access.infrastructure.telegram import TelegramRefusedError
from gorbusha.features.shop_bot.contracts.bot import SHOP_BOT, BotUpdate


class UpdateDispatch:
    """Hands each update of a connected bot to whoever answers it, exactly once."""

    def __init__(self, parts: TelegramParts, sender: TelegramSender) -> None:
        self._transactions = parts.transactions
        self._bot = parts.bot
        self._commands = parts.commands
        self._ports = parts.ports
        self._inbox = parts.inbox
        self._sender = sender

    async def apply(self, row: dict[str, Any], update: dict[str, Any]) -> None:
        """Apply one update once; a repeat and a body that is not an update change nothing."""
        update_id = update_id_of(update)
        token = self._sender.token_of(row)
        if update_id is None or token is None:
            return
        incoming = IncomingUpdate(row["account_id"], bot_id_of(token), update_id)

        async def handle() -> None:
            parsed = bot_update(update, row.get("bot_username"))
            if parsed is None:
                return
            await self._sender.sync_menu_once(incoming.account_id, token)
            if not await self._shop_takes(incoming.account_id, parsed):
                await self._staff_update(row, parsed, token)

        await self._inbox.take(incoming, handle)

    async def _shop_takes(self, account_id: UUID, parsed: BotUpdate) -> bool:
        for shop in self._ports.all(SHOP_BOT):
            if await shop.handle(account_id, parsed, self._sender):
                return True
        return False

    async def _staff_update(self, row: dict[str, Any], parsed: BotUpdate, token: str) -> None:
        account_id: UUID = row["account_id"]
        user_id: UUID | None = row["created_by"]
        if user_id is None or not await self._staff_allowed(row, parsed, user_id):
            return
        kind = await self._sender.kind_of(account_id)
        if kind is None:
            return
        reply = await self._commands.execute(
            CommandRequest(
                account_id,
                user_id,
                parsed.text or "",
                parsed.update_id,
                row["bot_username"] or "telegram_bot",
                kind,
            )
        )
        with suppress(TelegramRefusedError):
            await self._bot.send_message(token, str(parsed.chat_id), reply)

    async def _staff_allowed(self, row: dict[str, Any], parsed: BotUpdate, user_id: UUID) -> bool:
        if str(parsed.chat_id) != row["chat_id"] or parsed.text is None:
            return False
        if parsed.chat_type != "private":
            return False
        return await staff_allowed(
            self._transactions, self._ports, row["account_id"], user_id, parsed.text
        )
