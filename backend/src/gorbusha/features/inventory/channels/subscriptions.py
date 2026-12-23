"""What the store's showcase does with its purchases (ADR 0125)."""

from datetime import UTC, datetime, timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.inventory.application.supply_purchases import link_order
from gorbusha.features.orders.contracts.events import OrderCreated

DEADLINE: Final = timedelta(seconds=30)


def _store(event: OrderCreated, own: TenancyScope) -> TenancyScope:
    """The store whose goods the order changes, whichever side wrote the event."""
    del own
    return TenancyScope(org_id=event.store_org_id)


def subscriptions(ports: PortDirectory) -> tuple[EventSubscription[Any], ...]:
    """The consumer of the store's new orders."""

    async def link(session: AsyncSession, received: ReceivedEvent[OrderCreated]) -> None:
        event = received.event
        await link_order(session, ports, event.store_org_id, event.order_id, datetime.now(UTC))

    return (
        EventSubscription(
            consumer="inventory.order_goods",
            event=OrderCreated,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=link,
            scope=_store,
        ),
    )
