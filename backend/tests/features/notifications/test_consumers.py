"""Business event consumers queue fanout only for the side that should be notified."""

import uuid
from datetime import UTC, datetime
from typing import Any, cast

from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.messaging.contracts import MessageSent
from gorbusha.features.notifications.application.payloads import FanoutPayload
from gorbusha.features.notifications.channels.subscriptions import (
    subscriptions as consumers,
)
from gorbusha.features.notifications.channels.tasks import FANOUT_PUSH
from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.orders.contracts import OrderStatusChanged
from tests.features.notifications.bench import (
    NotificationsBench,
    notifications_bench,
)

__all__ = ["notifications_bench"]


class RecordingSender:
    """Captures queued tasks instead of writing them to Valkey."""

    def __init__(self) -> None:
        self.sent: list[tuple[object, Any]] = []

    async def send(self, task: object, payload: object) -> str:
        self.sent.append((task, payload))
        return str(len(self.sent))


def received[E: DomainEvent](event: E) -> ReceivedEvent[E]:
    return ReceivedEvent(event, uuid.uuid4(), 1, datetime.now(UTC), TenancyScope())


async def test_message_sent_fans_out_to_the_opposite_side(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    sender = RecordingSender()
    by_event = {
        item.event: item for item in consumers(bench.queue, cast("TaskSender", sender), bench.ports)
    }
    store_id, supplier_id, author = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    event = MessageSent(
        message_id=uuid.uuid4(),
        conversation_id=uuid.uuid4(),
        store_org_id=store_id,
        supplier_org_id=supplier_id,
        sender_org_id=store_id,
        sender_user_id=author,
        seq=1,
        kind="text",
        sent_at=datetime.now(UTC),
    )
    async with bench.transactions.begin(TenancyScope()) as session:
        await by_event[MessageSent].handle(session, received(event))
    [queued] = sender.sent
    assert queued[0] is FANOUT_PUSH
    payload = cast("FanoutPayload", queued[1])
    assert (payload.recipient_org_id, payload.target_panel) == (supplier_id, "dashboard")
    assert payload.category is NotificationCategory.MESSAGES
    assert payload.exclude_user_id == author

    reply = event.model_copy(update={"sender_org_id": supplier_id, "sender_user_id": uuid.uuid4()})
    async with bench.transactions.begin(TenancyScope()) as session:
        await by_event[MessageSent].handle(session, received(reply))
    payload = cast("FanoutPayload", sender.sent[-1][1])
    assert (payload.recipient_org_id, payload.target_panel) == (store_id, "store")


async def test_order_status_notifies_the_counterpart_and_both_sides_on_expiry(
    notifications_bench: NotificationsBench,
) -> None:
    bench = notifications_bench
    sender = RecordingSender()
    by_event = {
        item.event: item for item in consumers(bench.queue, cast("TaskSender", sender), bench.ports)
    }
    store_id, supplier_id = uuid.uuid4(), uuid.uuid4()

    def changed(actor: str) -> OrderStatusChanged:
        return OrderStatusChanged(
            order_id=uuid.uuid4(),
            store_org_id=store_id,
            supplier_org_id=supplier_id,
            from_status="sent",
            to_status="cancelled",
            actor_side=actor,
        )

    for actor, expected in (
        ("supplier", [(store_id, "store")]),
        ("store", [(supplier_id, "dashboard")]),
        ("system", [(store_id, "store"), (supplier_id, "dashboard")]),
    ):
        sender.sent.clear()
        async with bench.transactions.begin(TenancyScope()) as session:
            await by_event[OrderStatusChanged].handle(session, received(changed(actor)))
        assert [
            (
                cast("FanoutPayload", payload).recipient_org_id,
                cast("FanoutPayload", payload).target_panel,
            )
            for task, payload in sender.sent
            if task is FANOUT_PUSH
        ] == expected
