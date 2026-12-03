"""The port between the bot connection and the public showcase."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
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


@dataclass(frozen=True, slots=True)
class BotButton:
    """One inline button: a callback action, a URL or a phone request."""

    text: str
    data: str | None = None
    url: str | None = None
    request_contact: bool = False


BotKeyboard = tuple[tuple[BotButton, ...], ...]


@dataclass(frozen=True, slots=True)
class BotTarget:
    """Where a bot message goes: the account's bot in one chat."""

    home: Home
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

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        """Answer a button callback so the client stops its spinner."""
        ...


class ShopBot(Protocol):
    """The account's public showcase, if it is enabled."""

    async def handle(
        self,
        home: Home,
        account_id: UUID,
        update: BotUpdate,
        sender: BotSender,
    ) -> bool:
        """Handle a verified update; False leaves it to the staff commands."""
        ...


SHOP_BOT: PortKey[ShopBot] = PortKey("shop_bot.shop_bot")
BOT_SENDER: PortKey[BotSender] = PortKey("shop_bot.bot_sender")
