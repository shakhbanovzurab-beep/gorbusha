"""The native Telegram bot menu: commands by mode and the «Меню» button."""

from uuid import UUID

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram_commands import staff_commands
from gorbusha.features.api_access.infrastructure.telegram import (
    TelegramBot,
    TelegramRefusedError,
)
from gorbusha.features.shop_bot.contracts.bot import SHOP_BOT, BotCommand
from gorbusha.features.workspaces.contracts import AccountKind


async def set_menu(
    bot: TelegramBot,
    token: str,
    ports: PortDirectory,
    account_id: UUID,
    kind: AccountKind,
) -> None:
    """Set the command list and enable Telegram's native menu button."""
    commands = await menu_commands(ports, account_id, kind)
    await bot.set_commands(token, commands)
    await bot.set_menu_button(token)


async def ensure_menu(
    bot: TelegramBot,
    token: str,
    ports: PortDirectory,
    account_id: UUID,
    kind: AccountKind,
) -> bool:
    """Apply the menu once; False lets a later update retry after a refusal."""
    try:
        await set_menu(bot, token, ports, account_id, kind)
    except TelegramRefusedError:
        return False
    return True


async def menu_commands(
    ports: PortDirectory, account_id: UUID, kind: AccountKind
) -> tuple[BotCommand, ...]:
    for shop in ports.all(SHOP_BOT):
        commands = await shop.menu_commands(account_id)
        if commands is not None:
            return commands
    return staff_commands(kind)
