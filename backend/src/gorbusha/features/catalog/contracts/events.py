"""The catalogue events (G1.2): a price list and the market it changes."""

from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class PriceListUpdated(DomainEvent):
    """A price list was parsed: ready with this many offers, or failed with a code."""

    event_type: ClassVar[str] = "catalog.price_list.updated"
    version: ClassVar[int] = 1
    org_id: UUID
    price_list_id: UUID
    status: EventCode
    items_count: int


CATALOG_EVENTS: tuple[type[DomainEvent], ...] = (PriceListUpdated,)
