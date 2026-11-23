"""The sale facts other slices may subscribe to (G3.3)."""

from decimal import Decimal
from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class SaleRecorded(DomainEvent):
    """A consumer sale arrived from one of the store's channels."""

    event_type: ClassVar[str] = "sales.sale.recorded"
    version: ClassVar[int] = 1

    sale_id: UUID
    store_org_id: UUID
    channel: EventCode
    status: EventCode
    total: Decimal


SALES_EVENTS: tuple[type[DomainEvent], ...] = (SaleRecorded,)
