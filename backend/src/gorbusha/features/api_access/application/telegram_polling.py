"""Asking Telegram for the updates of the bots connected without a webhook.

Every bot is asked on its own: a bot that Telegram refuses, or whose account cannot be read,
neither stops the others nor makes them wait for its timeout.
"""

import asyncio
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Final

import structlog
from sqlalchemy import select

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.api_access.application.telegram_dispatch import apply_update, sync_menu_once
from gorbusha.features.api_access.application.telegram_inbox import polling_offset
from gorbusha.features.api_access.infrastructure.records import TelegramConnectionRecord
from gorbusha.features.api_access.infrastructure.telegram import TelegramRefusedError

if TYPE_CHECKING:
    from gorbusha.features.api_access.application.telegram import Telegram

# Ботов опрашивают одновременно: очередь по одному ждала бы тайм-аут каждого недоступного.
PARALLEL_BOTS: Final = 8
log = structlog.stdlib.get_logger(__name__)


async def poll_bots(service: Telegram) -> int:
    """One round over every active bot; how many updates were taken."""
    async with service._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
        records = await session.scalars(
            select(TelegramConnectionRecord)
            .where(TelegramConnectionRecord.status == "active")
            .order_by(TelegramConnectionRecord.account_id)
        )
        rows = [_row(record) for record in records]
    places = asyncio.Semaphore(PARALLEL_BOTS)

    async def one(row: dict[str, Any]) -> int:
        async with places:
            try:
                return await _poll_bot(service, row)
            except TelegramRefusedError:
                return 0
            except Exception:
                # Граница одного бота: остальные опрашиваются, этот — в следующем круге.
                log.exception("Опрос бота Telegram прерван", account_id=str(row["account_id"]))
                return 0

    return sum(await asyncio.gather(*(one(row) for row in rows)))


async def _poll_bot(service: Telegram, row: dict[str, Any]) -> int:
    cipher = row["token_ciphertext"]
    if cipher is None:
        return 0
    token = service._secrets.decrypt(cipher)
    await sync_menu_once(service, row["account_id"], token)
    if row["mode"] != "polling":
        return 0
    offset = polling_offset(row["last_update_id"], row["last_update_at"], datetime.now(UTC))
    updates = await service._bot.get_updates(token, offset)
    for update in updates:
        await apply_update(service, row, update)
    return len(updates)


def _row(record: TelegramConnectionRecord) -> dict[str, Any]:
    return {
        "account_id": record.account_id,
        "status": record.status,
        "bot_username": record.bot_username,
        "token_ciphertext": record.token_ciphertext,
        "webhook_secret_ciphertext": record.webhook_secret_ciphertext,
        "chat_id": record.chat_id,
        "events": record.events,
        "mode": record.mode,
        "created_by": record.created_by,
        "last_update_id": int(record.last_update_id),
        "last_update_at": record.last_update_at,
    }
