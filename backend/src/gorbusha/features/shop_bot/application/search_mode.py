"""The persistent Telegram search mode: prompt, exit button and payload check."""

from typing import Final

from gorbusha.features.shop_bot.application.sessions import SessionFacts
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard

SEARCH_PROMPT: Final = "Напишите название, бренд или модель — найдём в каталоге!"
EXIT_BUTTON: Final = BotButton("Выйти из поиска", data="search:exit")
EXIT_KEYBOARD: Final[BotKeyboard] = ((EXIT_BUTTON,),)
SEARCH_PRESERVING: Final = frozenset({"search", "noop"})
SEARCH_PRESERVING_PREFIXES: Final = ("p:", "add:", "co:", "fav:+:", "fav:-:")


def is_searching(session: SessionFacts | None) -> bool:
    """Whether the buyer is in the persistent search mode."""
    if session is None:
        return False
    if session.state == "ai":
        return True
    return session.state == "browse" and bool(session.payload.get("search"))


def preserves_search(data: str) -> bool:
    """Whether a callback stays inside the search results instead of leaving the mode."""
    return data in SEARCH_PRESERVING or data.startswith(SEARCH_PRESERVING_PREFIXES)


def with_exit(keyboard: BotKeyboard) -> BotKeyboard:
    """Append the explicit search exit button to a search result keyboard."""
    return (*keyboard, (EXIT_BUTTON,))
