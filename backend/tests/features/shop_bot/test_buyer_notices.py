"""The buyer reads the request as the store left it, once the change is committed."""

import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.sales.application.composition import AddedLine, Composition, KeptLine
from gorbusha.features.shop_bot.application.buyer_notices import BuyerNotices
from gorbusha.features.shop_bot.application.order_facts import OrderFacts, OrderLineFacts
from gorbusha.features.shop_bot.application.order_screens import TEXT_LIMIT, items_changed
from gorbusha.features.shop_bot.channels.subscriptions import subscriptions
from gorbusha.features.shop_bot.channels.tasks import (
    ITEMS_CHANGED_NOTICE,
    RequestNoticePayload,
    task_handlers,
)
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER
from gorbusha.features.shop_bot.contracts.events import ShopOrderItemsChanged
from tests.features.shop_bot.doubles import Sender
from tests.features.shop_bot.trade_world import BUYER, Trade, open_trade
from tests.harness.database_access import DatabaseAccess


@dataclass
class QueuedTasks:
    """The sender's double: what the subscription queued."""

    sent: list[tuple[object, object]] = field(default_factory=list)

    async def send(self, task: object, payload: object) -> str:
        self.sent.append((task, payload))
        return "task"


def notices(trade: Trade, sender: Sender) -> BuyerNotices:
    ports = PortDirectory()
    ports.install([BOT_SENDER.bind(sender)])
    return BuyerNotices(trade.orders, ports)


async def run_notice(trade: Trade, sender: Sender, order_id: uuid.UUID) -> None:
    (handler,) = task_handlers(notices(trade, sender))
    payload = RequestNoticePayload(org_id=trade.store, account_id=trade.store, order_id=order_id)
    await handler.handle(payload)


async def test_the_buyer_reads_the_new_composition_and_total(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5\nCase,B-2,500,5")
    await trade.percent(10)
    order = await trade.request("A-1", 5)
    (sale,) = await trade.sales()
    wanted = Composition((KeptLine(sale.items[0].id, 2),), (AddedLine("B-2", "Чехол <синий>", 1),))
    await trade.manage.edit_lines(trade.store, sale.id, wanted)
    sender = Sender()

    await run_notice(trade, sender, order.id)

    ((chat, text),) = sender.sent
    assert chat == BUYER.id
    assert order.number in text
    assert "Phone × 2 — 2 200 ₽" in text
    assert "Чехол &lt;синий&gt; × 1 — 550 ₽" in text
    assert "Итого: <b>2 750 ₽</b>" in text


async def test_a_cancelled_or_deleted_request_sends_nothing(db: DatabaseAccess) -> None:
    trade = await open_trade(db)
    await trade.load("Phone,A-1,1000,5")
    await trade.percent(10)
    order = await trade.request("A-1")
    await trade.orders.change_status(trade.store, order.id, "cancelled")
    sender = Sender()

    await run_notice(trade, sender, order.id)
    await run_notice(trade, sender, uuid.uuid4())

    assert sender.sent == []


async def test_the_event_queues_one_notice_for_its_request() -> None:
    tasks = QueuedTasks()
    (subscription,) = subscriptions(cast("TaskSender", tasks))
    event = ShopOrderItemsChanged(org_id=uuid.uuid4(), order_id=uuid.uuid4(), total=Decimal(10))
    received: ReceivedEvent[Any] = ReceivedEvent(
        event, uuid.uuid4(), 1, datetime.now(UTC), TenancyScope(org_id=event.org_id)
    )

    await subscription.handle(cast("AsyncSession", None), received)

    assert tasks.sent == [
        (
            ITEMS_CHANGED_NOTICE,
            RequestNoticePayload(
                org_id=event.org_id, account_id=event.org_id, order_id=event.order_id
            ),
        )
    ]


def test_a_long_request_is_shown_past_the_preview_and_still_fits_telegram() -> None:
    order = OrderFacts(
        id=uuid.uuid4(),
        number="БТ-00001",
        status="new",
        customer_name="Иван",
        customer_username="",
        phone="",
        telegram_user_id=1,
        address="",
        comment="",
        total=Decimal(20),
        currency="RUB",
        created_at=datetime.now(UTC),
        items=tuple(OrderLineFacts(f"S-{n}", f"Товар {n}", Decimal(1), 1) for n in range(20)),
    )

    assert "Товар 19 × 1" in items_changed(order)

    long = items_changed(replace(order, items=order.items * 50))
    assert len(long) <= TEXT_LIMIT
    assert "и ещё" in long
    assert "Итого" in long
