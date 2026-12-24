"""The inventory slice as composition sees it (G11.1)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY
from gorbusha.features.files.contracts import UPLOADS
from gorbusha.features.inventory.application.analytics import InventoryAnalyticsReader
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.import_recovery import ImportRecovery
from gorbusha.features.inventory.application.imports import StoreProductImports
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.price_changes import StorePriceReader
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.application.supply_desk import SupplyDesk
from gorbusha.features.inventory.application.supply_needs import SupplyNeeds
from gorbusha.features.inventory.application.supply_purchases import SupplyRemovals
from gorbusha.features.inventory.application.supply_shelf import SupplyShelf
from gorbusha.features.inventory.application.supply_sorter import SupplySorter
from gorbusha.features.inventory.application.supply_switch import SupplySwitch
from gorbusha.features.inventory.application.tasks import (
    FIND_UNSORTED,
    IMPORT_PRICE_LIST,
    PERIODIC_JOBS,
    RECOVER_IMPORTS,
    SORT_SUPPLY,
)
from gorbusha.features.inventory.channels.agent_specs import INVENTORY_TOOLS
from gorbusha.features.inventory.channels.agent_tools import inventory_tools
from gorbusha.features.inventory.channels.http.categories import build_categories_router
from gorbusha.features.inventory.channels.http.markup import build_markup_router
from gorbusha.features.inventory.channels.http.pdf_export import build_pdf_router
from gorbusha.features.inventory.channels.http.products import build_products_router
from gorbusha.features.inventory.channels.http.supply import build_supply_router
from gorbusha.features.inventory.channels.http.supply_shelf import build_supply_shelf_router
from gorbusha.features.inventory.channels.subscriptions import subscriptions
from gorbusha.features.inventory.contracts.analytics import INVENTORY_ANALYTICS
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT
from gorbusha.features.inventory.infrastructure.category_model import CategoryModel
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.inventory.infrastructure.records import STORE_PRODUCT_MODELS
from gorbusha.features.orders.contracts.inventory import PURCHASE_REMOVALS, STORE_PURCHASES
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.contracts.prices import PENDING_SALE_PRICES, STORE_PRICES
from gorbusha.features.studio.contracts import MODEL_ROUTES, ModelRole, ModelRoleUnconfiguredError
from gorbusha.features.workspaces.contracts.tools import ACCOUNT_TOOLS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The store's assortment over its orders, sales and settings."""
    products = StoreProducts(services.transactions, services.ports)
    imports = StoreProductImports(
        services.transactions,
        services.ports,
        (services.objects, ImportJobs(services.valkey)),
        services.tasks,
    )
    categories = StoreCategories(services.transactions, services.ports)
    markups = StoreMarkups(services.transactions, services.ports)
    recovery = ImportRecovery(services.transactions, services.tasks)

    sorter = SupplySorter(
        services.transactions, services.ports, _category_model(services), services.tasks
    )

    async def recover(payload: ScopedTaskPayload) -> None:
        del payload
        await recovery.run()

    async def find_unsorted(payload: ScopedTaskPayload) -> None:
        del payload
        await sorter.sweep()

    yield FeatureParts(
        http_routers=(
            build_products_router(products, imports, services.transactions, services.ports),
            build_categories_router(categories, products, services.transactions, services.ports),
            build_markup_router(markups, services.transactions, services.ports),
            build_pdf_router(services.transactions, services.ports),
            build_supply_router(
                SupplyDesk(services.transactions, services.ports),
                SupplyNeeds(services.transactions, services.ports),
                services.transactions,
                services.ports,
            ),
            build_supply_shelf_router(
                SupplyShelf(services.transactions, services.ports),
                services.transactions,
                services.ports,
            ),
        ),
        provides=(
            STORE_ASSORTMENT.bind(StoreAssortmentReader(products, categories)),
            STORE_PRICES.bind(StorePriceReader(services.ports)),
            INVENTORY_ANALYTICS.bind(InventoryAnalyticsReader(products)),
            ACCOUNT_TOOLS.bind(SupplySwitch(services.ports)),
            PURCHASE_REMOVALS.bind(SupplyRemovals(services.ports)),
        ),
        task_handlers=(
            TaskHandler(IMPORT_PRICE_LIST, imports.run),
            TaskHandler(RECOVER_IMPORTS, recover),
            TaskHandler(FIND_UNSORTED, find_unsorted),
            TaskHandler(SORT_SUPPLY, sorter.run),
        ),
        periodic_jobs=PERIODIC_JOBS,
        subscriptions=subscriptions(services.ports),
        agent_tools=inventory_tools(
            services.transactions,
            services.ports,
            (products, categories, markups, ActionItems(services.effects, services.outbox)),
            services.settings.calendar.business,
        ),
    )


def _category_model(services: CoreServices) -> CategoryModel:
    """The model of the platform's `price_import` role: the same goods, the same names."""

    async def route() -> ModelRoute | None:
        routes = services.ports.all(MODEL_ROUTES)
        if not routes:
            return None
        try:
            return await routes[0].platform_route(ModelRole.PRICE_IMPORT)
        except ModelRoleUnconfiguredError:
            return None

    return CategoryModel(services.ai, route)


INVENTORY: Final = FeatureModule(
    name="inventory",
    build=build,
    agent_tools=INVENTORY_TOOLS,
    models=STORE_PRODUCT_MODELS,
    requires=(
        STORE_PURCHASES,
        STORE_SALES,
        UPLOADS,
        PRICE_LIST_READER,
        MARKET_SUPPLY,
        PENDING_SALE_PRICES,
    ),
)
