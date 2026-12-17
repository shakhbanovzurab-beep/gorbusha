"""Applying one Telegram update: the shop bot first, then the staff cabinet commands."""

from contextlib import suppress
from typing import TYPE_CHECKING, Any
from uuid import UUID

from gorbusha.features.api_access.application.telegram_access import staff_allowed
from gorbusha.features.api_access.application.telegram_commands import CommandRequest
from gorbusha.features.api_access.application.telegram_menu import ensure_menu
from gorbusha.features.api_access.application.telegram_updates import bot_update
from gorbusha.features.api_access.infrastructure.telegram import TelegramRefusedError
from gorbusha.features.shop_bot.contracts.bot import SHOP_BOT, BotUpdate

if TYPE_CHECKING:
    from gorbusha.features.api_access.application.telegram import Telegram


async def apply_update(service: Telegram, row: dict[str, Any], update: dict[str, Any]) -> None:
    """Apply one update; duplicates, outdated and malformed updates are ignored."""
    update_id = update.get("update_id")
    if not isinstance(update_id, int) or update_id <= int(row["last_update_id"]):
        return
    parsed = bot_update(update, row.get("bot_username"))
    if parsed is None:
        return
    org_id = row["account_id"]
    token = _token(service, row)
    if token is None:
        return
    await _sync_menu(service, org_id, token)
    if await _shop_takes(service, org_id, parsed, update_id):
        return
    await _staff_update(service, row, org_id, parsed, update_id)


def _token(service: Telegram, row: dict[str, Any]) -> str | None:
    cipher = row.get("token_ciphertext")
    return None if cipher is None else service._secrets.decrypt(cipher)


async def _sync_menu(service: Telegram, org_id: UUID, token: str) -> None:
    if org_id in service._menu_synced:
        return
    kind = await service._kind(org_id)
    if kind is not None and await ensure_menu(service._bot, token, service._ports, org_id, kind):
        service._menu_synced.add(org_id)


async def _shop_takes(service: Telegram, org_id: UUID, parsed: BotUpdate, update_id: int) -> bool:
    for shop in service._ports.all(SHOP_BOT):
        if await shop.handle(org_id, parsed, service):
            await service._remember(org_id, update_id)
            return True
    return False


async def _staff_update(
    service: Telegram,
    row: dict[str, Any],
    org_id: UUID,
    parsed: BotUpdate,
    update_id: int,
) -> None:
    user_id = row["created_by"]
    if not await _staff_allowed(service, row, org_id, parsed, user_id):
        await service._remember(org_id, update_id)
        return
    kind = await service._kind(org_id)
    if kind is None:
        await service._remember(org_id, update_id)
        return
    reply = await service._commands.execute(
        CommandRequest(
            org_id,
            user_id,
            parsed.text or "",
            update_id,
            row["bot_username"] or "telegram_bot",
            kind,
        )
    )
    token = _token(service, row)
    if token is not None:
        with suppress(TelegramRefusedError):
            await service._bot.send_message(token, str(parsed.chat_id), reply)
    await service._remember(org_id, update_id)


async def _staff_allowed(
    service: Telegram,
    row: dict[str, Any],
    org_id: UUID,
    parsed: BotUpdate,
    user_id: UUID | None,
) -> bool:
    if user_id is None or str(parsed.chat_id) != row["chat_id"] or parsed.text is None:
        return False
    if parsed.chat_type != "private":
        return False
    return await staff_allowed(service._transactions, service._ports, org_id, user_id, parsed.text)
