"""The port between the bot connection and the public showcase."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class BotUser:
    """The Telegram person behind a message."""

    id: int
    username: str | None = None
    first_name: str = ""
    last_name: str | None = None
    language_code: str | None = None


@dataclass(frozen=True, slots=True)
class BotDocument:
    """A file sent to the bot in a private chat."""

    file_id: str
    file_name: str | None = None
    mime_type: str | None = None
    file_size: int | None = None


@dataclass(frozen=True, slots=True)
class BotUpdate:
    """One update already verified by the connection: a message or a button callback."""

    update_id: int
    chat_id: int
    chat_type: str
    user: BotUser
    text: str | None = None
    callback_id: str | None = None
    callback_data: str | None = None
    message_id: int | None = None
    phone: str | None = None
    bot_username: str | None = None
    document: BotDocument | None = None


@dataclass(frozen=True, slots=True)
class BotButton:
    """One inline button: a callback action, a URL or a phone request."""

    text: str
    data: str | None = None
    url: str | None = None
    request_contact: bool = False


BotKeyboard = tuple[tuple[BotButton, ...], ...]


@dataclass(frozen=True, slots=True)
class BotCommand:
    """One command of Telegram's native bot menu."""

    command: str
    description: str


@dataclass(frozen=True, slots=True)
class BotTarget:
    """Where a bot message goes: the account's bot in one chat."""

    account_id: UUID
    chat_id: int


class BotSender(Protocol):
    """Sending through the account's connected bot; implemented by api_access."""

    async def send(
        self,
        target: BotTarget,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> int | None:
        """Send one message and return its Telegram message id."""
        ...

    async def notify(self, target: BotTarget, text: str) -> None:
        """Send a short status notice that disappears on its own."""
        ...

    async def edit(
        self,
        target: BotTarget,
        message_id: int,
        text: str,
        keyboard: BotKeyboard = (),
    ) -> None:
        """Replace the text and keyboard of one message."""
        ...

    async def delete(self, target: BotTarget, message_id: int) -> None:
        """Delete one bot message; a refused deletion stays silent."""
        ...

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        """Answer a button callback so the client stops its spinner."""
        ...

    async def sync_menu(self, account_id: UUID) -> None:
        """Update the connected bot's native command menu for its current mode."""
        ...

    async def send_document(
        self, target: BotTarget, filename: str, content: bytes, caption: str = ""
    ) -> bool:
        """Send a file to the chat; False when the bot cannot deliver it."""
        ...

    async def download_document(self, account_id: UUID, file_id: str) -> bytes | None:
        """Download a document received by the account's bot, or None on failure."""
        ...


class ShopBot(Protocol):
    """The account's public showcase, if it is enabled."""

    async def handle(self, account_id: UUID, update: BotUpdate, sender: BotSender) -> bool:
        """Handle a verified update; False leaves it to the staff commands."""
        ...

    async def menu_commands(self, account_id: UUID) -> tuple[BotCommand, ...] | None:
        """The buyer commands while the showcase is open; None when it is closed."""
        ...


SHOP_BOT: PortKey[ShopBot] = PortKey("shop_bot.shop_bot")
BOT_SENDER: PortKey[BotSender] = PortKey("shop_bot.bot_sender")
