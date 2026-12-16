"""The main Telegram menu of the public showcase."""

from html import escape

from gorbusha.features.shop_bot.application.settings import SettingsFacts
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard


def main_menu(settings: SettingsFacts) -> tuple[str, BotKeyboard]:
    """Two-column menu grid with catalogue, service, export and import actions."""
    text = escape(settings.description) if settings.description else "🛍️"
    keyboard: BotKeyboard = (
        (BotButton("Каталог", data="catalog"), BotButton("Поиск", data="search")),
        (BotButton("Избранное", data="favorites"), BotButton("Корзина", data="cart")),
        (BotButton("Мои заказы", data="orders"), BotButton("Мои данные", data="profile")),
        (BotButton("Связаться", data="contact"), BotButton("Скачать прайс", data="download")),
    )
    return text, keyboard
