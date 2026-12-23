"""Sending a draft with live delivery: the supplier sees the new order at once.

`DraftSender` writes the orders in its own transaction; once it returns they are committed,
and each one is announced to the store and the supplier on their account topics. A repeated
send announces the same orders again, which only makes the cabinets re-read them.
"""

from uuid import UUID

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.application.facts import OrderFacts
from gorbusha.features.orders.application.realtime import OrderStatusChange, OrderTopics
from gorbusha.features.orders.application.send import DraftSender
from gorbusha.features.orders.application.sent_orders import OrderOrigin


class LiveDraftSender(DraftSender):
    """A draft sender that announces the orders it created to both sides."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        outbox: EventOutbox,
        topics: OrderTopics,
    ) -> None:
        super().__init__(transactions, ports, outbox)
        self._topics = topics

    async def send(
        self,
        org_id: UUID,
        user_id: UUID,
        draft_id: UUID,
        origin: OrderOrigin | None = None,
    ) -> tuple[OrderFacts, ...]:
        """Send once and announce the committed orders."""
        orders = await super().send(org_id, user_id, draft_id, origin)
        await self._topics.created(tuple(_change(order) for order in orders))
        return orders


def draft_sender(
    transactions: Transactions,
    ports: PortDirectory,
    outbox: EventOutbox,
    topics: OrderTopics | None,
) -> DraftSender:
    """The live sender when the topics are wired, the plain one otherwise (tests, scripts)."""
    if topics is None:
        return DraftSender(transactions, ports, outbox)
    return LiveDraftSender(transactions, ports, outbox, topics)


def _change(order: OrderFacts) -> OrderStatusChange:
    return OrderStatusChange(
        order_id=order.id,
        store_org_id=order.store_id,
        supplier_org_id=order.supplier_id,
        status=order.status,
        payment=order.payment,
    )
