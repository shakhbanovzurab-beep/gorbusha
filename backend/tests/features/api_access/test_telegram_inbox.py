"""Every update of a bot is taken once: out of order, repeated, renumbered or broken."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import pytest_asyncio
from redis.asyncio import Redis

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.telegram import (
    Telegram,
    TelegramDraft,
    TelegramParts,
)
from gorbusha.features.api_access.application.telegram_commands import TelegramCommands
from gorbusha.features.api_access.application.telegram_inbox import polling_offset
from gorbusha.features.api_access.domain.keys import TelegramMode, WebhookEvent
from gorbusha.features.shop_bot.contracts.bot import (
    SHOP_BOT,
    BotCommand,
    BotSender,
    BotUpdate,
)
from gorbusha.features.workspaces.contracts import PUBLIC_ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.api_access.test_telegram import TOKEN, Bot, access, box, inbox
from tests.features.catalog.test_market import row, seed_supplier
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


class Shop:
    """The showcase as the inbox sees it: takes every update, or fails as told."""

    def __init__(self) -> None:
        self.texts: list[str | None] = []
        self.failures: list[Exception] = []
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()

    async def handle(self, account_id: uuid.UUID, update: BotUpdate, sender: BotSender) -> bool:
        del account_id, sender
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.failures:
            raise self.failures.pop(0)
        self.texts.append(update.text)
        return True

    async def menu_commands(self, account_id: uuid.UUID) -> tuple[BotCommand, ...] | None:
        del account_id
        return ()


class PolledBot(Bot):
    """Telegram's queue of one or several bots, by token."""

    def __init__(self) -> None:
        super().__init__()
        self.queues: dict[str, list[dict[str, Any]]] = {}
        self.broken: set[str] = set()
        self.offsets: list[int] = []

    async def get_updates(self, token: str, offset: int) -> list[dict[str, Any]]:
        self.offsets.append(offset)
        if token in self.broken:
            raise RuntimeError("неожиданный ответ Telegram")
        return [item for item in self.queues.get(token, []) if item["update_id"] >= offset]


def message(update_id: int, text: str) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {"chat": {"id": 42, "type": "private"}, "from": {"id": 7}, "text": text},
    }


def service_of(db: DatabaseAccess, valkey: Redis, bot: Bot, shop: Shop) -> Telegram:
    ports = PortDirectory()
    ports.install([PUBLIC_ACCOUNT_READER.bind(AccountDirectory()), SHOP_BOT.bind(shop)])
    return Telegram(
        TelegramParts(
            db.transactions,
            bot,
            box(),
            TelegramCommands(ports),
            "https://gorbusha.example",
            ports,
            inbox(db, valkey),
        )
    )


async def connected(
    db: DatabaseAccess,
    service: Telegram,
    token: str = TOKEN,
    mode: TelegramMode = TelegramMode.WEBHOOK,
) -> uuid.UUID:
    account = await seed_supplier(db, (row("Phone", "Apple", "100", f"A-{token[:3]}", 1),))
    draft = TelegramDraft(token, "42", [WebhookEvent.ORDER_CREATED], mode)
    await service.connect(access(account, uuid.uuid4()), draft)
    return account


async def test_updates_out_of_order_are_all_taken_and_a_repeat_is_not(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    del run_slot
    bot, shop = Bot(), Shop()
    service = service_of(db, valkey, bot, shop)
    account = await connected(db, service)
    assert bot.webhook is not None
    secret = bot.webhook[2]

    for update in (message(101, "второе"), message(100, "первое"), message(101, "второе")):
        await service.handle_webhook(account, secret, update)
    # После недели тишины Telegram считает заново, с меньшего числа.
    await service.handle_webhook(account, secret, message(5, "через неделю"))

    assert shop.texts == ["второе", "первое", "через неделю"]


async def test_a_repeat_during_the_work_is_refused_and_not_applied_twice(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    del run_slot
    bot, shop = Bot(), Shop()
    service = service_of(db, valkey, bot, shop)
    account = await connected(db, service)
    assert bot.webhook is not None
    secret = bot.webhook[2]
    shop.gate = asyncio.Event()

    first = asyncio.create_task(service.handle_webhook(account, secret, message(1, "заказ")))
    await asyncio.wait_for(shop.entered.wait(), 10)
    with pytest.raises(AppError) as refused:
        await service.handle_webhook(account, secret, message(1, "заказ"))
    shop.gate.set()
    await first
    await service.handle_webhook(account, secret, message(1, "заказ"))

    assert refused.value.code == "telegram_update_in_progress"
    assert shop.texts == ["заказ"]


async def test_a_broken_update_is_skipped_and_one_the_database_refused_comes_again(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    del run_slot
    bot, shop = Bot(), Shop()
    service = service_of(db, valkey, bot, shop)
    account = await connected(db, service)
    assert bot.webhook is not None
    secret = bot.webhook[2]

    shop.failures = [KeyError("ошибка обработчика")]
    await service.handle_webhook(account, secret, message(1, "ломает обработчик"))
    await service.handle_webhook(account, secret, message(1, "ломает обработчик"))
    shop.failures = [DatabaseUnavailableError()]
    with pytest.raises(DatabaseUnavailableError):
        await service.handle_webhook(account, secret, message(2, "повторится"))
    await service.handle_webhook(account, secret, message(2, "повторится"))

    assert shop.texts == ["повторится"]


@pytest_asyncio.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's database access: only its role reads the bots of every account."""
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as found:
        await found.gate.verify_at_start()
        yield found


async def test_one_broken_bot_does_not_stop_the_polling_of_the_others(
    db: DatabaseAccess, workers: DatabaseAccess, valkey: Redis
) -> None:
    bot, shop = PolledBot(), Shop()
    service = service_of(workers, valkey, bot, shop)
    await connected(db, service, "111:broken", TelegramMode.POLLING)
    await connected(db, service, "222:healthy", TelegramMode.POLLING)
    bot.broken = {"111:broken"}
    bot.queues = {"222:healthy": [message(10, "раз"), message(11, "два")]}

    first = await service.poll()
    second = await service.poll()

    assert (first, second) == (2, 0)
    assert shop.texts == ["раз", "два"]
    assert sorted(bot.offsets) == [0, 0, 0, 12]


async def test_another_bot_in_the_same_account_starts_its_own_numbering(
    db: DatabaseAccess, workers: DatabaseAccess, run_slot: RunSlot, valkey: Redis
) -> None:
    bot, shop = PolledBot(), Shop()
    service = service_of(workers, valkey, bot, shop)
    account = await connected(db, service, "111:first", TelegramMode.POLLING)
    bot.queues = {"111:first": [message(900, "старый бот")]}
    await service.poll()
    await service.connect(
        access(account, uuid.uuid4()),
        TelegramDraft("333:next", "42", [WebhookEvent.ORDER_CREATED], TelegramMode.POLLING),
    )
    bot.queues = {"333:next": [message(3, "новый бот")]}
    await service.poll()
    await run_slot.claimed.connection.execute(
        "UPDATE telegram_connections SET last_update_at = now() - interval '8 days'"
    )
    bot.queues = {"333:next": [message(1, "снова со случайного числа")]}
    await service.poll()

    assert shop.texts == ["старый бот", "новый бот", "снова со случайного числа"]


def test_polling_continues_after_the_last_update_until_the_numbering_may_change() -> None:
    now = datetime(2026, 12, 22, tzinfo=UTC)
    assert polling_offset(0, None, now) == 0
    assert polling_offset(7, now - timedelta(days=5), now) == 8
    assert polling_offset(7, now - timedelta(days=6), now) == 0
