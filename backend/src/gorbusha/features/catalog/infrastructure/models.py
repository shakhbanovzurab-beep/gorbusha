"""Every table of the catalogue, for the migrations and the isolation gate."""

from gorbusha.features.catalog.infrastructure.market_records import (
    MarketListing,
    MarkupOverride,
    MarkupRule,
)
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    PriceList,
    PriceListImport,
    ProductOffer,
    Vendor,
)
from gorbusha.features.catalog.infrastructure.supplier_group_records import CatalogSupplierGroup
from gorbusha.features.catalog.infrastructure.work_records import (
    CatalogAutomation,
    CatalogExport,
    CatalogRun,
    CatalogView,
)

CATALOG_MODELS = (
    Vendor,
    PriceList,
    PriceListImport,
    CatalogSupplierGroup,
    CatalogProduct,
    CatalogAlias,
    ProductOffer,
    MarkupRule,
    MarkupOverride,
    MarketListing,
    CatalogView,
    CatalogExport,
    CatalogAutomation,
    CatalogRun,
)
