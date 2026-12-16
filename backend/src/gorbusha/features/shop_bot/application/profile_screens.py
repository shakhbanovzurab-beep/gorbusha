"""Screens of the buyer's first acquaintance and saved profile."""

from html import escape

from gorbusha.features.shop_bot.application.customers import CustomerFacts
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard

FIELDS = ("name", "username", "phone", "address")
BACK_MENU = BotButton("← В меню", data="menu")
PROMPTS = {
    "name": "Как вас зовут? Напишите имя и фамилию.",
    "username": "Укажите ваш Telegram username (например, @ivan).",
    "phone": "📱 Напишите номер телефона сообщением — например, +7 999 123-45-67.",
    "address": "🏠 Укажите адрес доставки или напишите «самовывоз».",
}
LABELS = {"name": "Имя", "username": "Telegram", "phone": "Телефон", "address": "Адрес"}


def missing_field(customer: CustomerFacts) -> str | None:
    """The first profile field that is still empty."""
    values = {
        "name": customer.name.strip(),
        "username": (customer.username or "").strip(),
        "phone": (customer.phone or "").strip(),
        "address": customer.address.strip(),
    }
    return next((field for field in FIELDS if not values[field]), None)


def profile_prompt(
    field: str, customer: CustomerFacts, *, welcome: bool = False, editing: bool = False
) -> tuple[str, BotKeyboard]:
    text = PROMPTS[field]
    if welcome:
        hello = (
            f"👋 Здравствуйте, {escape(customer.name)}!" if customer.name else "👋 Здравствуйте!"
        )
        text = f"{hello} Давайте познакомимся.\n\n{text}"
    rows: list[tuple[BotButton, ...]] = []
    if field == "phone":
        rows.append((BotButton("📱 Поделиться номером", request_contact=True),))
    if editing:
        rows.append((BotButton("Отмена", data="profile"),))
    return text, tuple(rows)


def profile_card(customer: CustomerFacts) -> tuple[str, BotKeyboard]:
    username = f"@{escape(customer.username)}" if customer.username else "—"
    text = "\n".join(
        [
            "👤 <b>Мои данные</b>",
            "",
            f"Имя: {escape(customer.name or '—')}",
            f"Telegram: {username}",
            f"Телефон: {escape(customer.phone or '—')}",
            f"Адрес: {escape(customer.address or '—')}",
        ]
    )
    keyboard = (
        (BotButton("✏️ Имя", data="profile:name"), BotButton("✏️ Username", data="profile:username")),
        (
            BotButton("✏️ Телефон", data="profile:phone"),
            BotButton("✏️ Адрес", data="profile:address"),
        ),
        (BACK_MENU,),
    )
    return text, keyboard


def onboarding_done(customer: CustomerFacts) -> str:
    name = escape(customer.name or "")
    return f"✅ Спасибо, {name}! Данные сохранены — теперь заказы оформляются без повторного ввода."
