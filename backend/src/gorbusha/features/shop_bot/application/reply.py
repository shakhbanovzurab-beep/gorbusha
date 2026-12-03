"""Small sending helpers shared by the showcase flows."""

from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard, BotTarget


async def reply(turn: Turn, text: str, keyboard: BotKeyboard = ()) -> None:
    """Edit the callback's message, or send a new one for a plain message."""
    if turn.update.message_id is not None:
        await turn.sender.edit(
            BotTarget(turn.home, turn.account_id, turn.update.chat_id),
            turn.update.message_id,
            text,
            keyboard,
        )
    else:
        await turn.sender.send(
            BotTarget(turn.home, turn.account_id, turn.update.chat_id), text, keyboard
        )


async def send(turn: Turn, text: str) -> None:
    await turn.sender.send(BotTarget(turn.home, turn.account_id, turn.update.chat_id), text)


async def notify(turn: Turn, text: str) -> None:
    """A short status notice: the bot deletes it a second after sending."""
    await turn.sender.notify(BotTarget(turn.home, turn.account_id, turn.update.chat_id), text)


async def send_to(turn: Turn, chat_id: int, text: str, keyboard: BotKeyboard = ()) -> None:
    await turn.sender.send(BotTarget(turn.home, turn.account_id, chat_id), text, keyboard)
