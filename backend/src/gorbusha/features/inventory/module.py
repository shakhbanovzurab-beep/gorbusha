"""The inventory slice as composition sees it (G11.1)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.channels.http.products import build_products_router
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT
from gorbusha.features.inventory.infrastructure.records import STORE_PRODUCT_MODELS
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.sales.contracts.inventory import STORE_SALES


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The store's assortment over its orders, sales and settings."""
    products = StoreProducts(services.transactions, services.ports)
    yield FeatureParts(
        http_routers=(build_products_router(products, services.transactions, services.ports),),
        provides=(STORE_ASSORTMENT.bind(StoreAssortmentReader(products)),),
    )


INVENTORY: Final = FeatureModule(
    name="inventory",
    build=build,
    models=STORE_PRODUCT_MODELS,
    requires=(STORE_PURCHASES, STORE_SALES),
)
