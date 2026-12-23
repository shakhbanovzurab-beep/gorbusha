"""Announcing a markup change in the transaction that saves it.

The rebuild of the listings is a task, and a task queued after the commit can be lost: the
queue refuses it, or the process dies in between. The rule would then be saved while the
stores keep seeing the old prices. The event commits with the rule, and its consumer queues
the rebuild until the queue accepts it.
"""

import re
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.features.catalog.contracts.events import MarkupChanged
from gorbusha.features.catalog.domain.markup import MarkupScope
from gorbusha.features.catalog.infrastructure.records import CatalogProduct

# Что можно назвать в событии: код, а не текст человека (`EventCode`).
CODE: Final = re.compile(r"[a-z0-9_.:-]{1,64}")


async def announce_markup(
    session: AsyncSession, outbox: EventOutbox, org_id: UUID, scope: MarkupScope, target: str
) -> None:
    """Write the event for the listings of this scope; a target without products needs none."""
    event = await _event_of(session, org_id, scope, target)
    if event is not None:
        await outbox.add(session, event)


async def _event_of(
    session: AsyncSession, org_id: UUID, scope: MarkupScope, target: str
) -> MarkupChanged | None:
    if scope is MarkupScope.CATEGORY and CODE.fullmatch(target):
        return MarkupChanged(org_id=org_id, markup_scope=scope.value, category=target)
    if scope is MarkupScope.VENDOR:
        vendor_id = _uuid(target)
        if vendor_id is None:
            return None
        return MarkupChanged(org_id=org_id, markup_scope=scope.value, vendor_id=vendor_id)
    if scope is MarkupScope.PRODUCT:
        product_id = await session.scalar(
            select(CatalogProduct.id).where(
                CatalogProduct.org_id == org_id, CatalogProduct.key == target
            )
        )
        if product_id is None:
            return None
        return MarkupChanged(org_id=org_id, markup_scope=scope.value, product_id=product_id)
    # Категория не из словаря в событие не помещается: пересобираем всю витрину — это
    # дольше, но результат тот же.
    return MarkupChanged(org_id=org_id, markup_scope=MarkupScope.ALL.value)


def _uuid(value: str) -> UUID | None:
    try:
        return UUID(value)
    except ValueError:
        return None
