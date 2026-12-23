"""Catalog's own consumer: a saved markup rule rebuilds the listings of its scope.

The rebuild takes the catalogue lock in batches, so it stays a task of its own; the consumer
only queues it. A refused queue fails the delivery, and the delivery is repeated: the rebuild
is queued at least once, and a second rebuild of the same rules changes nothing.
"""

from datetime import timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.catalog.application.tasks import (
    RECOMPUTE_LISTINGS,
    CatalogTaskSender,
    RecomputePayload,
)
from gorbusha.features.catalog.contracts.events import MarkupChanged

DEADLINE: Final = timedelta(seconds=30)


def subscriptions(tasks: CatalogTaskSender) -> tuple[EventSubscription[Any], ...]:
    """The consumers of catalog's events inside the slice."""

    async def rebuild(session: AsyncSession, received: ReceivedEvent[MarkupChanged]) -> None:
        del session
        await tasks.send(RECOMPUTE_LISTINGS, rebuild_of(received.event))

    return (
        EventSubscription(
            consumer="catalog.markup_changed",
            event=MarkupChanged,
            queue=TaskQueue.BULK,
            deadline=DEADLINE,
            handle=rebuild,
        ),
    )


def rebuild_of(event: MarkupChanged) -> RecomputePayload:
    """The rebuild a markup change asks for."""
    target = event.category or event.vendor_id or event.product_id
    return RecomputePayload(
        org_id=event.org_id,
        markup_scope=event.markup_scope,
        target=None if target is None else str(target),
    )
