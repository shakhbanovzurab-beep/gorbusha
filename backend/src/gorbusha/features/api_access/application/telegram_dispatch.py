"""Applying one Telegram update: the shop bot first, then the staff cabinet commands."""

from contextlib import suppress
from typing import TYPE_CHECKING, Any
from uuid import UUID

from gorbusha.features.api_access.application.telegram_access import staff_allowed
from gorbusha.features.api_access.application.telegram_commands import CommandRequest
from gorbusha.features.api_access.application.telegram_inbox import (
    IncomingUpdate,
    bot_id_of,
    update_id_of,
)
from gorbusha.features.api_access.application.telegram_menu import ensure_menu
from gorbusha.features.api_access.application.telegram_updates import bot_update
from gorbusha.features.api_access.infrastructure.telegram import TelegramRefusedError
from gorbusha.features.shop_bot.contracts.bot import SHOP_BOT, BotUpdate

if TYPE_CHECKING:
    from gorbusha.features.api_access.application.telegram import Telegram


async def apply_update(service: Telegram, row: dict[str, Any], update: dict[str, Any]) -> None:
    """Apply one update once; a repeat and a body that is not an update change nothing."""
    update_id = update_id_of(update)
    token = _token(service, row)
    if update_id is None or token is None:
        return
    incoming = IncomingUpdate(row["account_id"], bot_id_of(token), update_id)

    async def handle() -> None:
        parsed = bot_update(update, row.get("bot_username"))
        if parsed is None:
            return
        await sync_menu_once(service, incoming.account_id, token)
        if not await _shop_takes(service, incoming.account_id, parsed):
            await _staff_update(service, row, parsed, token)

    await service._inbox.take(incoming, handle)


def _token(service: Telegram, row: dict[str, Any]) -> str | None:
    cipher = row.get("token_ciphertext")
    return None if cipher is None else service._secrets.decrypt(cipher)


async def sync_menu_once(service: Telegram, org_id: UUID, token: str) -> None:
    """Set the bot's native menu the first time this process meets the bot."""
    if org_id in service._menu_synced:
        return
    kind = await service._kind(org_id)
    if kind is not None and await ensure_menu(service._bot, token, service._ports, org_id, kind):
        service._menu_synced.add(org_id)


async def _shop_takes(service: Telegram, org_id: UUID, parsed: BotUpdate) -> bool:
    for shop in service._ports.all(SHOP_BOT):
        if await shop.handle(org_id, parsed, service):
            return True
    return False


async def _staff_update(
    service: Telegram, row: dict[str, Any], parsed: BotUpdate, token: str
) -> None:
    org_id: UUID = row["account_id"]
    user_id: UUID | None = row["created_by"]
    if user_id is None or not await _staff_allowed(service, row, parsed, user_id):
        return
    kind = await service._kind(org_id)
    if kind is None:
        return
    reply = await service._commands.execute(
        CommandRequest(
            org_id,
            user_id,
            parsed.text or "",
            parsed.update_id,
            row["bot_username"] or "telegram_bot",
            kind,
        )
    )
    with suppress(TelegramRefusedError):
        await service._bot.send_message(token, str(parsed.chat_id), reply)


async def _staff_allowed(
    service: Telegram, row: dict[str, Any], parsed: BotUpdate, user_id: UUID
) -> bool:
    if str(parsed.chat_id) != row["chat_id"] or parsed.text is None:
        return False
    if parsed.chat_type != "private":
        return False
    return await staff_allowed(
        service._transactions, service._ports, row["account_id"], user_id, parsed.text
    )
