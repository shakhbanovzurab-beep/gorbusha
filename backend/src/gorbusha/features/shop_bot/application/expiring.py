"""Bot messages that remove themselves after a delay, cancellable on interaction."""

import asyncio
from uuid import UUID

from gorbusha.features.shop_bot.contracts.bot import BotSender, BotTarget

_TASKS: dict[tuple[UUID, int, int], asyncio.Task[None]] = {}


def schedule_delete(sender: BotSender, target: BotTarget, message_id: int, seconds: float) -> None:
    """Delete one message after the delay; a later interaction can cancel it."""
    key = (target.account_id, target.chat_id, message_id)
    cancel_delete(*key)
    task = asyncio.create_task(_remove(sender, target, message_id, seconds))
    _TASKS[key] = task

    def done(finished: asyncio.Task[None]) -> None:
        _forget(key, finished)

    task.add_done_callback(done)


def cancel_delete(account_id: UUID, chat_id: int, message_id: int) -> None:
    """Cancel a planned deletion when the message is edited by a new interaction."""
    task = _TASKS.pop((account_id, chat_id, message_id), None)
    if task is not None and not task.done():
        task.cancel()


async def _remove(sender: BotSender, target: BotTarget, message_id: int, seconds: float) -> None:
    await asyncio.sleep(seconds)
    await sender.delete(target, message_id)


def _forget(key: tuple[UUID, int, int], task: asyncio.Task[None]) -> None:
    if _TASKS.get(key) is task:
        _TASKS.pop(key, None)
