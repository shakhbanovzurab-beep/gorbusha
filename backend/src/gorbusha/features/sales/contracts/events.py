"""The sale facts other slices may subscribe to (G3.3)."""

from datetime import datetime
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
    occurred_at: datetime | None = None


class SaleDeleted(DomainEvent):
    """A sale was removed: it was recorded by mistake or is gone for good."""

    event_type: ClassVar[str] = "sales.sale.deleted"
    version: ClassVar[int] = 1

    sale_id: UUID
    store_org_id: UUID
    channel: EventCode
    total: Decimal
    occurred_at: datetime


SALES_EVENTS: tuple[type[DomainEvent], ...] = (SaleRecorded, SaleDeleted)
