"""The catalogue contracts (G1.2): its events for the outbox."""

from gorbusha.features.catalog.contracts.events import (
    CATALOG_EVENTS,
    PriceChanged,
    PriceListUpdated,
    StockChanged,
)

__all__ = ["CATALOG_EVENTS", "PriceChanged", "PriceListUpdated", "StockChanged"]

from gorbusha.features.catalog.contracts.market import (
    MARKET_STOCK,
    MarketQuote,
    MarketStock,
)
from gorbusha.features.catalog.contracts.open import (
    OPEN_CATALOG,
    OpenCatalog,
    OpenPrice,
    OpenProduct,
    OpenProductPage,
    OpenSku,
    OpenStock,
    OpenSupplier,
)

__all__ += ["MARKET_STOCK", "MarketQuote", "MarketStock"]

__all__ += [
    "OPEN_CATALOG",
    "OpenCatalog",
    "OpenPrice",
    "OpenProduct",
    "OpenProductPage",
    "OpenSku",
    "OpenStock",
    "OpenSupplier",
]
