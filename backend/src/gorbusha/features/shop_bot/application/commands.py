"""The native Telegram menu commands of the public showcase."""

from typing import Final

from gorbusha.features.shop_bot.contracts.bot import BotCommand

SHOP_COMMANDS: Final[tuple[BotCommand, ...]] = (
    BotCommand("start", "Открыть меню"),
    BotCommand("catalog", "Каталог товаров"),
    BotCommand("search", "Поиск товаров"),
    BotCommand("favorites", "Избранное"),
    BotCommand("cart", "Корзина"),
    BotCommand("orders", "Мои заказы"),
    BotCommand("profile", "Мои данные"),
    BotCommand("contact", "Связаться с продавцом"),
    BotCommand("download", "Скачать прайс"),
)


def slash_command(text: str | None) -> str:
    """The command token without a bot mention, or an empty string for ordinary text."""
    if not text:
        return ""
    token = text.split(maxsplit=1)[0].lower()
    return token.split("@", 1)[0] if token.startswith("/") else ""
