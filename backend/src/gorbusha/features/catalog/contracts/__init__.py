"""The catalogue contracts (G1.2): its events for the outbox."""

from gorbusha.features.catalog.contracts.events import (
    CATALOG_EVENTS,
    PriceChanged,
    PriceListUpdated,
)

__all__ = ["CATALOG_EVENTS", "PriceChanged", "PriceListUpdated"]
