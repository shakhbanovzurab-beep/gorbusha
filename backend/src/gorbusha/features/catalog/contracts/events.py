"""The catalogue events (G1.2): a price list and the market it changes."""

from decimal import Decimal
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


class StockChanged(DomainEvent):
    """A supplier's stock for one SKU changed through the open API."""

    event_type: ClassVar[str] = "catalog.stock.changed"
    version: ClassVar[int] = 1
    org_id: UUID
    product_id: UUID
    stock: int | None


class PriceChanged(DomainEvent):
    """A product's purchase or sale price changed during a rebuild."""

    event_type: ClassVar[str] = "catalog.price.changed"
    version: ClassVar[int] = 1
    org_id: UUID
    product_id: UUID
    old_purchase: Decimal | None
    old_sale: Decimal | None
    new_purchase: Decimal
    new_sale: Decimal


class MarkupChanged(DomainEvent):
    """A markup rule changed: the listings of this scope are to be rebuilt.

    The scope is `all`, `category`, `vendor` or `product`; the field of the same name holds
    its target. The event commits with the rule, so a saved rule always reaches the listings.
    """

    event_type: ClassVar[str] = "catalog.markup.changed"
    version: ClassVar[int] = 1
    org_id: UUID
    markup_scope: EventCode
    category: EventCode | None = None
    vendor_id: UUID | None = None
    product_id: UUID | None = None


CATALOG_EVENTS: tuple[type[DomainEvent], ...] = (
    PriceListUpdated,
    PriceChanged,
    StockChanged,
    MarkupChanged,
)
